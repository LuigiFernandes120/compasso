"""
Monta o cenário de demonstração.

Usa os serviços dos apps, e não `objects.create`: assim os dados obedecem às mesmas regras das
telas, com atividade, permissões e avisos de verdade. Os serviços gravam tudo com a hora atual;
por isso, no fim, as datas são espalhadas para trás (`_backdate`).

Mesmo resultado a cada execução: o sorteio usa uma semente fixa, e as datas partem de hoje.
"""

import random
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.compositions import services as compositions
from apps.compositions.models import AttachmentVersion, Composition, CompositionVersion
from apps.finance import services as finance
from apps.finance.models import Expense
from apps.finance.services import ExpenseData
from apps.notifications.deadlines import deadline_notifications
from apps.notifications.models import Notification
from apps.notifications.services import send, unsent
from apps.profiles import services as profiles
from apps.profiles.models import ArtistProfile, Genre, Participant
from apps.projects import services as projects
from apps.projects.models import ActivityLog, Comment, Project
from apps.releases import services as releases
from apps.releases.models import Release
from apps.rights import services as rights
from apps.rights.models import RevenueDistribution, RevenueEntry, RightsSplit
from apps.rights.services import RevenueData, ShareData
from apps.streaming import services as streaming
from apps.streaming.models import MetricEntry, Platform
from apps.workflow import services as workflow
from apps.workflow.models import StageChange, Task
from apps.workflow.stages import Stage

from . import DEMO_PASSWORD, demo_email, media
from .content import COMMENTS, SONGS, STAGE_NOTES, TASKS

User = get_user_model()
Verb = ActivityLog.Verb

SEED = 42
MONTHS = 12
PLATFORMS = ("spotify", "youtube_music", "deezer")
EP = ("janela", "cafe", "rua", "julho")


def months_back(day: date, count: int) -> date:
    """Dia 1 do mês que veio `count` meses antes do de `day`."""
    index = day.year * 12 + day.month - 1 - count
    return date(index // 12, index % 12 + 1, 1)


def _days(count: int) -> timedelta:
    return timedelta(days=count)


class DemoBuilder:
    def __init__(self):
        self.rng = random.Random(SEED)
        self.today = timezone.localdate()
        self.users, self.artists, self.projects = {}, {}, {}
        self.songs, self.people, self.releases = {}, {}, {}
        # Doze meses completos: o mês atual ainda não terminou e pareceria uma queda.
        self.released_on = months_back(self.today, MONTHS)

    def run(self) -> dict[str, int]:
        self.create()
        # Os avisos só nascem depois do commit (notifications/events.py).
        self.finish_notifications()
        return self.summary()

    @transaction.atomic
    def create(self) -> None:
        self._users()
        self._artists()
        self._projects()
        self._songs()
        self._participants()
        self._files_and_versions()
        self._tasks()
        self._comments()
        self._releases()
        self._metrics()
        self._rights()
        self._revenues()
        self._finance()
        self._backdate()

    # --- Pessoas -----------------------------------------------------------------------

    def _users(self):
        people = (
            ("ana", "Ana Ribeiro", "Ana", ["artist", "composer"], "Compositora e cantora."),
            ("bruno", "Bruno Tavares", "Bruno", ["producer"], "Produtor e guitarrista."),
            ("carla", "Carla Nunes", "Carla", ["manager"], "Empresária de artistas."),
            ("admin", "Equipe Compasso", "Equipe", [], ""),
        )
        for slug, full_name, display_name, functions, bio in people:
            staff = slug == "admin"
            user = User.objects.create_user(
                demo_email(slug),
                DEMO_PASSWORD,
                full_name=full_name,
                is_staff=staff,
                is_superuser=staff,
                onboarding_completed=True,
            )
            profile = profiles.ensure_profile(user)
            profile.display_name, profile.functions, profile.bio = display_name, functions, bio
            if not staff:
                profile.avatar = media.picture(
                    self.rng, "foto.png", display_name[0], side=256, centered=True
                )
            profile.save()
            self.users[slug] = user

    def _artists(self):
        ana, bruno, carla = (self.users[name] for name in ("ana", "bruno", "carla"))
        genres = {genre.name: genre for genre in Genre.objects.all()}
        self.genres = genres
        # O administrador pode ter mudado a lista: só entram os gêneros que existem.
        pick = lambda *names: [genres[name] for name in names if name in genres]  # noqa: E731
        solo = profiles.create_artist_profile(
            owner=ana,
            stage_name="Ana Ribeiro",
            bio="Canções de violão e janela aberta, escritas entre Manaus e o resto do mundo.",
            genres=pick("MPB", "Indie"),
            photo=media.picture(self.rng, "ana.png", "AR", centered=True),
        )
        band = profiles.create_artist_profile(
            owner=bruno,
            stage_name="Maré Baixa",
            bio="Trio de rock que ensaia alto e volta para casa a pé.",
            genres=pick("Rock", "Indie"),
            photo=media.picture(self.rng, "banda.png", "MB", centered=True),
        )
        profiles.add_member(band, email=ana.email, by=bruno)
        link = profiles.invite_manager(
            solo,
            email=carla.email,
            by=ana,
            can_view_compositions=True,
            can_view_metrics=True,
            can_view_finance=True,
        )
        link = profiles.accept_link(link, by=carla)
        profiles.share_personal_expenses(link, by=ana, allowed=True)
        self.artists = {"solo": solo, "banda": band}

    def _projects(self):
        ana, bruno = self.users["ana"], self.users["bruno"]
        ep = projects.create_project(
            by=ana,
            name="EP Janela Aberta",
            description="As quatro faixas do primeiro EP solo.",
            cover=media.picture(self.rng, "projeto.png", "Janela Aberta"),
        )
        projects.add_member(ep, user=bruno, role="editor", by=ana)
        band = projects.create_project(
            by=bruno, name="Disco da Maré Baixa", description="Músicas para o álbum de estreia."
        )
        projects.add_member(band, user=ana, role="editor", by=bruno)
        self.projects = {"ep": ep, "banda": band}

    def _participants(self):
        """Cada pessoa mantém os próprios contatos; `Téo` e `Lia` não têm conta."""
        for owner, names in {"ana": ("ana", "bruno"), "bruno": ("bruno", "ana")}.items():
            by = self.users[owner]
            for name in names:
                account = self.users[name]
                person = profiles.create_participant(
                    by=by, name=account.full_name, email=account.email
                )
                self.people[owner, name] = profiles.link_participant(person, by=by)
        for owner, slug, name in (("ana", "teo", "Téo Lins"), ("bruno", "lia", "Lia Prado")):
            self.people[owner, slug] = profiles.create_participant(by=self.users[owner], name=name)
        for spec in SONGS:
            song, by = self.songs[spec.slug], self.users[spec.owner]
            guest = "teo" if spec.owner == "ana" else "lia"
            credits = [(spec.owner, "composer"), (spec.owner, "lyricist")]
            if spec.artist:
                credits += [("ana", "performer"), ("bruno", "producer"), (guest, "arranger")]
            for name, role in credits:
                compositions.add_credit(
                    song, participant=self.people[spec.owner, name], role=role, by=by
                )

    # --- Músicas -----------------------------------------------------------------------

    def _songs(self):
        ana, bruno, carla = (self.users[name] for name in ("ana", "bruno", "carla"))
        for number, spec in enumerate(SONGS, start=1):
            by = self.users[spec.owner]
            song = compositions.create_composition(
                by=by,
                title=spec.title,
                genre=self.genres.get(spec.genre),
                status=spec.status,
                key=spec.key,
                bpm=spec.bpm,
                tags=spec.tags,
                explicit=spec.explicit,
                notes=spec.notes,
                composed_on=self.today - _days(spec.age),
                isrc=f"BR-DEM-24-{number:05d}" if spec.slug in EP else "",
                artist_profiles=[self.artists[spec.artist]] if spec.artist else [],
            )
            self.songs[spec.slug] = song
            if spec.lyrics:
                lyrics = [
                    dict(zip(("kind", "label", "text"), row, strict=True)) for row in spec.lyrics
                ]
                compositions.set_lyrics(song, lyrics, by=by)
            if spec.project:
                projects.add_composition(self.projects[spec.project], song, by=by)
                # O serviço grava numa cópia travada; esta ficaria sem o projeto.
                song.refresh_from_db()
            for old, new in pairwise(Stage.values[: Stage.values.index(spec.stage) + 1]):
                assert old == song.current_stage
                workflow.change_stage(song, new, by, note=STAGE_NOTES.get(new, ""))
        # Um papel de cada tipo, além dos que vêm dos projetos.
        for slug, user, role in (
            ("farol", bruno, "admin"),
            ("farol", carla, "commenter"),
            ("segunda", bruno, "editor"),
            ("segunda", carla, "viewer"),
            ("carta", bruno, "commenter"),
        ):
            projects.add_member(self.songs[slug], user=user, role=role, by=ana)
        projects.invite(self.songs["carta"], email=demo_email("convidado"), role="viewer", by=ana)

    def _files_and_versions(self):
        ana, bruno = self.users["ana"], self.users["bruno"]
        tone = lambda name, seconds: media.tone(self.rng, name, seconds)  # noqa: E731
        for slug in EP:
            song = self.songs[slug]
            compositions.upload_new_attachment(
                song, by=bruno, category="master", title="Master final", file=tone("master.wav", 3)
            )
        self.files = {}
        for slug, by, category, title, seconds in (
            ("cafe", bruno, "instrumental", "Piano elétrico da ponte", 2),
            ("farol", bruno, "master", "Mix", 3),
            ("segunda", ana, "demo", "Demo de voz e violão", 2),
            ("carta", ana, "demo", "Demo no piano", 2),
            ("contramao", bruno, "stem", "Guitarra base", 1),
            ("onibus", bruno, "demo", "Ensaio gravado", 2),
        ):
            self.files[slug] = compositions.upload_new_attachment(
                self.songs[slug],
                by=by,
                category=category,
                title=title,
                file=tone(f"{slug}.wav", seconds),
            )
        compositions.upload_new_version(
            self.files["farol"], by=bruno, file=tone("farol-2.wav", 3), note="Voz 1 dB abaixo"
        )
        cover = media.picture(self.rng, "farol.png", "Farol")
        compositions.upload_new_attachment(
            self.songs["farol"], by=ana, category="cover", title="Capa provisória", file=cover
        )
        sheet = media.document("mapa.pdf", ["Farol: mapa da gravação", "Voz, violão, sintetizador"])
        compositions.upload_new_attachment(
            self.songs["farol"], by=ana, category="document", title="Mapa da gravação", file=sheet
        )
        for slug, by in (("janela", ana), ("farol", ana), ("contramao", bruno)):
            song = self.songs[slug]
            compositions.create_version(song, author=by, note="Primeira letra completa")
            section = song.lyric_sections.filter(kind="verse").first()
            compositions.update_section(
                section,
                by=by,
                kind=section.kind,
                label=section.label,
                text=f"{section.text}\n(repete a última linha)",
            )
            compositions.update_composition(song, by=by, bpm=song.bpm + 2)
            compositions.create_version(song, author=by, note="Verso maior e andamento novo")

    def _tasks(self):
        self.tasks = []
        for slug, title, assignee, due, priority, status, stage in TASKS:
            song = self.songs[slug]
            by = song.created_by
            task = workflow.create_task(
                song,
                by=by,
                title=title,
                assignee=self.users[assignee] if assignee else None,
                due_date=None if due is None else self.today + _days(due),
                priority=priority,
                stage=stage,
            )
            if status != "todo":
                task = workflow.set_task_status(task, status, by=task.assignee)
            self.tasks.append(task)

    def _comments(self):
        for slug, author, body in COMMENTS:
            projects.add_comment(
                "composition", self.songs[slug].pk, by=self.users[author], body=body
            )
        first = self.tasks[1]
        projects.add_comment("task", first.pk, by=self.users["bruno"], body="Só falta o refrão.")
        projects.add_comment(
            "attachment",
            self.files["farol"].pk,
            by=self.users["ana"],
            body="A versão 2 resolveu a voz. Podemos seguir.",
        )

    # --- Lançamentos e métricas --------------------------------------------------------

    def _releases(self):
        ana, bruno = self.users["ana"], self.users["bruno"]
        solo, band = self.artists["solo"], self.artists["banda"]
        soon, later = self.today + _days(20), self.today + _days(110)
        album = ("contramao", "sinal", "onibus")
        plan = (
            ("ep", ana, solo, "Janela Aberta", "ep", self.released_on, EP, "released"),
            ("farol", ana, solo, "Farol", "single", soon, ("farol",), "scheduled"),
            ("album", bruno, band, "Contramão", "album", later, album, "planned"),
        )
        platforms = {item.slug: item for item in Platform.objects.filter(slug__in=PLATFORMS)}
        self.platforms = [platforms[slug] for slug in PLATFORMS]
        for number, (slug, by, artist, title, kind, day, tracks, status) in enumerate(plan, 1):
            release = releases.create_release(
                by=by,
                artist_profile=artist,
                title=title,
                kind=kind,
                release_date=day,
                upc=f"78900000000{number:02d}",
                distributor="Distribuidora Exemplo",
                cover=media.picture(self.rng, "capa.png", title),
            )
            releases.set_tracklist(release, [self.songs[track] for track in tracks], by=by)
            if status != "planned":
                release = releases.set_status(release, "scheduled", by=by).release
            if status == "released":
                release = releases.set_status(release, "released", by=by).release
                releases.set_links(release, self._links("album/janela-aberta"), by=by)
            self.releases[slug] = release
        profiles.set_artist_links(solo, self._links("ana-ribeiro"), by=ana)
        self.artists["solo"] = profiles.update_public_page(
            solo,
            by=ana,
            is_public=True,
            slug=solo.slug,
            **dict.fromkeys(profiles.PUBLIC_BLOCKS, True),
        )

    def _links(self, path: str) -> dict:
        # example.com é reservado para exemplos: não leva à página de ninguém.
        return {item: f"https://example.com/{item.slug}/{path}" for item in self.platforms}

    def _metrics(self):
        """Doze meses: estreia forte, queda e retomada, com um tamanho por plataforma."""
        rng, ana, bruno = self.rng, self.users["ana"], self.users["bruno"]
        size = dict(zip(self.platforms, (1.0, 0.45, 0.2), strict=True))
        for index in range(MONTHS):
            month = months_back(self.today, MONTHS - index)
            season = (1.5, 1.2, 1.0, 0.85, 0.8, 0.75, 0.9, 1.05, 1.1, 1.2, 1.35, 1.4)[index]
            for platform, share in size.items():
                for slug, base in zip(EP, (9000, 6200, 4100, 2800), strict=True):
                    streams = int(base * season * share * rng.uniform(0.9, 1.1))
                    values = {
                        "streams": streams,
                        "likes": int(streams * rng.uniform(0.04, 0.07)),
                        "saves": int(streams * rng.uniform(0.02, 0.04)),
                    }
                    streaming.set_metrics_bulk(
                        self.songs[slug], platform, "month", month, values, ana
                    )
                for artist, by, base in (("solo", ana, 7000), ("banda", bruno, 900)):
                    values = {
                        "monthly_listeners": int(base * season * share * rng.uniform(0.9, 1.1)),
                        "followers": int(base * share * (0.5 + index * 0.06)),
                    }
                    streaming.set_metrics_bulk(
                        self.artists[artist], platform, "month", month, values, by
                    )

    # --- Direitos e dinheiro -----------------------------------------------------------

    def _split(self, slug, kind, start, *rows, answer=True):
        """`rows`: (participante, papel, percentual). Com `answer`, todos aceitam."""
        song = self.songs[slug]
        owner = song.created_by
        prefix = owner.email.partition("@")[0]
        shares = [
            ShareData(self.people[prefix, name], role, Decimal(percentage))
            for name, role, percentage in rows
        ]
        split = rights.create_draft(song, kind, start, shares, owner)
        rights.submit_split(split, owner)
        waiting = split.shares.filter(acceptance="pending").select_related("participant__user")
        for share in waiting:
            account = share.participant.user
            # Sem `answer`, só quem enviou aceita: o convidado encontra o pedido na tela.
            if answer or account == owner:
                rights.respond_share(share, account, accept=True)

    def _rights(self):
        for slug in EP:
            start = self.released_on
            self._split(
                slug, "authorship", start, ("ana", "lyricist", "50"), ("teo", "melodist", "50")
            )
            self._split(
                slug,
                "master",
                start,
                ("ana", "performer", "60"),
                ("bruno", "producer", "30"),
                ("teo", "arranger", "10"),
            )
        # Um pedido aberto para cada lado: Bruno responde a Ana, e Ana responde a Bruno.
        self._split(
            "farol",
            "master",
            self.today,
            ("ana", "performer", "65"),
            ("bruno", "producer", "35"),
            answer=False,
        )
        self._split(
            "contramao",
            "authorship",
            self.today,
            ("bruno", "melodist", "50"),
            ("ana", "lyricist", "25"),
            ("lia", "other", "25"),
            answer=False,
        )

    def _amount(self, low: int, high: int) -> Decimal:
        # Sorteado em centavos: dinheiro nunca passa por float (AGENTS.md §4).
        return Decimal(self.rng.randrange(low * 100, high * 100)) / 100

    def _revenues(self):
        ana, spotify, youtube = self.users["ana"], *self.platforms[:2]
        cent = Decimal("0.01")
        for quarter in range(MONTHS // 3):
            start = months_back(self.today, MONTHS - quarter * 3)
            end = months_back(self.today, MONTHS - quarter * 3 - 3) - _days(1)
            for slug in EP:
                gross = self._amount(180, 900)
                fee, taxes = ((gross * Decimal(r)).quantize(cent) for r in ("0.15", "0.05"))
                sales = [RevenueData("master", spotify, start, end, gross, fee, taxes)]
                if slug in EP[:2]:
                    rate = Decimal(self.rng.randrange(50000, 58000)) / 10000
                    sales.append(
                        RevenueData(
                            "master",
                            youtube,
                            start,
                            end,
                            self._amount(20, 120),
                            currency="USD",
                            exchange_rate=rate,
                        )
                    )
                    sales.append(RevenueData("publishing", None, start, end, self._amount(60, 260)))
                for data in sales:
                    entry = rights.register_revenue(self.songs[slug], data, user=ana)
                    self._pay(entry, quarter)

    def _pay(self, entry, quarter: int):
        """Dois trimestres pagos, um pela metade e o último em aberto."""
        parts = list(entry.distributions.order_by("pk"))
        paid = {0: parts, 1: parts, 2: parts[:1]}.get(quarter, [])
        day = min(entry.period_end + _days(20), self.today)
        for part in paid:
            receipt = None
            if quarter == 0 and entry.composition_id == self.songs["janela"].pk:
                receipt = media.document("comprovante.pdf", ["Comprovante de pagamento"])
            rights.mark_paid(part, day, receipt=receipt, user=self.users["ana"])

    def _finance(self):
        ana, bruno = self.users["ana"], self.users["bruno"]
        ep, farol, album = (self.releases[slug] for slug in ("ep", "farol", "album"))
        band = self.projects["banda"]
        launch = (self.today - self.released_on).days
        rows = (
            (ana, "release", ep, "studio", "Diárias de estúdio", "2400.00", launch + 60),
            (ana, "release", ep, "producer", "Produção das quatro faixas", "1800.00", launch + 45),
            (ana, "release", ep, "marketing", "Fotos de divulgação", "650.00", launch + 20),
            (
                ana,
                "release",
                ep,
                "marketing",
                "Impulsionamento no lançamento",
                "480.50",
                launch - 5,
            ),
            (ana, "release", farol, "studio", "Gravação de voz", "550.00", 45),
            (ana, "release", farol, "video", "Sinal do videoclipe", "900.00", 12),
            (ana, "personal", None, "equipment", "Cordas e capotraste", "149.90", 80),
            (ana, "personal", None, "equipment", "Microfone condensador", "1290.00", 200),
            (ana, "personal", None, "other", "Transporte para ensaios", "86.40", 9),
            (bruno, "project", band, "studio", "Sala de ensaio", "320.00", 25),
            (bruno, "project", band, "equipment", "Peles de bateria", "410.75", 50),
            (bruno, "personal", None, "equipment", "Plugin de mixagem", "399.00", 33),
        )
        for user, scope, target, category, description, amount, days in rows:
            data = ExpenseData(
                scope=scope,
                category=category,
                description=description,
                amount=Decimal(amount),
                date=self.today - _days(days),
                release=target if scope == "release" else None,
                project=target if scope == "project" else None,
                paid_to=self.people["ana", "bruno"] if category == "producer" else None,
            )
            receipt = None
            if category == "studio":
                receipt = media.document("recibo.pdf", [description, f"R$ {amount}"])
            finance.add_expense(data, receipt=receipt, user=user)
        budgets = (
            (ep, ana, (("studio", "2000"), ("producer", "1800"), ("marketing", "1500"))),
            (farol, ana, (("studio", "600"), ("video", "2500"), ("marketing", "800"))),
            (album, bruno, (("studio", "6000"), ("producer", "4000"), ("video", "3000"))),
        )
        for release, user, lines in budgets:
            for category, planned in lines:
                finance.set_budget(release, category, Decimal(planned), user=user)

    # --- Datas -------------------------------------------------------------------------

    def _backdate(self):
        """
        Espalha a história de cada música entre o dia em que nasceu e hoje.

        Cada evento da atividade e o registro a que ele se refere recebem a mesma hora: o
        histórico de etapas, os comentários e as versões contam a mesma história.
        """
        now = timezone.now()
        for spec in SONGS:
            song = self.songs[spec.slug]
            # Uma música lançada para de mudar logo depois do lançamento.
            end = _days(330) if spec.slug in EP else timedelta(hours=self.rng.randrange(2, 60))
            begin, end = now - _days(spec.age), now - end
            logs = list(ActivityLog.objects.filter(composition=song).order_by("pk"))
            step = (end - begin) / max(1, len(logs) - 1)
            when = {log.pk: begin + step * index for index, log in enumerate(logs)}
            for log in logs:
                log.created_at = when[log.pk]
            ActivityLog.objects.bulk_update(logs, ["created_at"])
            Composition.objects.filter(pk=song.pk).update(created_at=begin, updated_at=end)
            history = StageChange.objects.filter(composition=song).order_by("pk")
            history.filter(from_stage="").update(changed_at=begin)
            related = (
                (Verb.STAGE_CHANGED, history.exclude(from_stage=""), "changed_at"),
                (Verb.TASK_CREATED, Task.objects.filter(composition=song), "created_at"),
                (Verb.VERSION_CREATED, song.versions, "created_at"),
                (
                    Verb.FILE_UPLOADED,
                    AttachmentVersion.objects.filter(attachment__composition=song, number=1),
                    "created_at",
                ),
            )
            for verb, rows, field in related:
                times = [when[log.pk] for log in logs if log.verb == verb]
                for row, moment in zip(rows.order_by("pk"), times, strict=True):
                    type(row)._base_manager.filter(pk=row.pk).update(**{field: moment})
            for log in logs:
                if log.verb == Verb.COMMENTED:
                    Comment.objects.filter(pk=log.data["comment"]).update(created_at=when[log.pk])
        for task in Task.objects.filter(pk__in=[task.pk for task in self.tasks], status="done"):
            # Concluída um dia antes do prazo.
            Task.objects.filter(pk=task.pk).update(
                completed_at=now + timedelta(days=(task.due_date - self.today).days - 1)
            )

    def finish_notifications(self):
        """Avisos de prazo, e os demais espalhados: os últimos de cada pessoa ficam por ler."""
        accounts = list(self.users.values())
        mine = {user.pk for user in accounts}
        send(unsent([item for item in deadline_notifications() if item.recipient_id in mine]))
        now = timezone.now()
        for user in accounts:
            rows = list(Notification.objects.filter(recipient=user).order_by("-pk"))
            for index, row in enumerate(rows):
                row.created_at = now - timedelta(hours=1 + 5 * index)
                row.read_at = None if index < 6 else row.created_at + timedelta(hours=1)
            Notification.objects.bulk_update(rows, ["created_at", "read_at"])

    # --- Resumo ------------------------------------------------------------------------

    def summary(self) -> dict[str, int]:
        users, songs = list(self.users.values()), list(self.songs.values())
        found = {
            "Contas": len(users),
            "Perfis artísticos": ArtistProfile.objects.filter(members__in=users).distinct().count(),
            "Projetos": Project.objects.filter(memberships__user__in=users).distinct().count(),
            "Composições": len(songs),
            "Versões": CompositionVersion.objects.filter(composition__in=songs).count(),
            "Arquivos": AttachmentVersion.objects.filter(attachment__composition__in=songs).count(),
            "Tarefas": Task.objects.filter(composition__in=songs).count(),
            "Comentários": Comment.objects.filter(author__in=users).count(),
            "Participantes": Participant.objects.filter(created_by__in=users).count(),
            "Lançamentos": Release.objects.filter(artist_profile__in=self.artists.values()).count(),
            "Métricas": MetricEntry.objects.filter(created_by__in=users).count(),
            "Divisões de direitos": RightsSplit.objects.filter(composition__in=songs).count(),
            "Receitas": RevenueEntry.objects.filter(composition__in=songs).count(),
            "Pagamentos feitos": RevenueDistribution.objects.filter(
                entry__composition__in=songs, status="paid"
            ).count(),
            "Despesas": Expense.objects.filter(owner__in=users).count(),
            "Notificações": Notification.objects.filter(recipient__in=users).count(),
        }
        return found


def build() -> dict[str, int]:
    return DemoBuilder().run()
