# Tarefas agendadas

O Compasso não tem um processo próprio em segundo plano (D-032). Quatro comandos precisam rodar de tempos em tempos, e quem os chama é o **agendador do seu sistema operacional**.

| Comando | O que faz | Frequência sugerida |
|---|---|---|
| `check_deadlines` | Avisa os responsáveis por tarefas que vencem em até 2 dias ou já venceram | todo dia, de manhã |
| `expire_invitations` | Marca como expirados os convites com mais de 7 dias | todo dia |
| `purge_trash` | Apaga de vez o que está na lixeira há mais de 30 dias, incluindo o que era de contas excluídas | todo dia |
| `purge_notifications` | Apaga as notificações lidas há mais de 90 dias | uma vez por semana |

Todos podem rodar mais de uma vez sem problema: um aviso já enviado não se repete. `check_deadlines`, `purge_trash` e `purge_notifications` aceitam `--dry-run`, que só mostra o que seria feito.

**O banco precisa estar ligado** (`docker compose up -d db`). Se ele estiver desligado, o comando falha sem alterar nada, e a próxima execução faz o trabalho.

"Hoje" é o dia no fuso do projeto (`TIME_ZONE` no `.env`). O horário do agendamento segue o relógio do computador.

Nos exemplos, troque `/caminho/do/compasso` pela pasta do projeto.

## Linux e macOS (cron)

Abra a lista de tarefas com `crontab -e` e acrescente:

```cron
0 8 * * * cd /caminho/do/compasso && .venv/bin/python manage.py check_deadlines >> "$HOME/compasso-agendado.log" 2>&1
10 8 * * * cd /caminho/do/compasso && .venv/bin/python manage.py expire_invitations >> "$HOME/compasso-agendado.log" 2>&1
20 8 * * * cd /caminho/do/compasso && .venv/bin/python manage.py purge_trash >> "$HOME/compasso-agendado.log" 2>&1
30 8 * * 1 cd /caminho/do/compasso && .venv/bin/python manage.py purge_notifications >> "$HOME/compasso-agendado.log" 2>&1
```

- `crontab -l` mostra o que está agendado; para cancelar, apague as linhas em `crontab -e`.
- O cron não recupera um horário perdido com o computador desligado. Se isso for comum, troque `0 8 * * *` por `0 * * * *` (de hora em hora) no `check_deadlines`.
- No macOS, o cron pode precisar de permissão de "Acesso Total ao Disco" para ler pastas como Documentos.

## Windows (Agendador de Tarefas)

No Prompt de Comando:

```bat
schtasks /Create /TN "Compasso - prazos" /SC DAILY /ST 08:00 /TR "cmd /c cd /d C:\caminho\do\compasso && .venv\Scripts\python.exe manage.py check_deadlines"
schtasks /Create /TN "Compasso - convites" /SC DAILY /ST 08:10 /TR "cmd /c cd /d C:\caminho\do\compasso && .venv\Scripts\python.exe manage.py expire_invitations"
schtasks /Create /TN "Compasso - lixeira" /SC DAILY /ST 08:20 /TR "cmd /c cd /d C:\caminho\do\compasso && .venv\Scripts\python.exe manage.py purge_trash"
schtasks /Create /TN "Compasso - limpeza" /SC WEEKLY /D MON /ST 08:30 /TR "cmd /c cd /d C:\caminho\do\compasso && .venv\Scripts\python.exe manage.py purge_notifications"
```

- Para testar: `schtasks /Run /TN "Compasso - prazos"`. Para cancelar: `schtasks /Delete /TN "Compasso - prazos"`.
- Para rodar um horário perdido, abra a tarefa no Agendador, aba **Configurações**, e marque "Executar a tarefa o mais cedo possível após uma inicialização agendada ter sido perdida".
