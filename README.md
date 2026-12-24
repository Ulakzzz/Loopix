# Loopix

Grava mouse e teclado (com tempo e movimento), deixa editar cada ação e repete em loop.

## Abrir no Windows

Baixe o `Loopix.exe` pronto, sem instalar nada: na aba
[Actions](https://github.com/Ulakzzz/Loopix/actions/workflows/windows.yml), abra a execução mais
recente com sucesso e baixe **Loopix** em *Artifacts* (é preciso estar conectado ao GitHub).

Para rodar pelo código: instale o [Python](https://www.python.org/downloads/) 3.10 ou mais novo e
dê dois cliques em `iniciar.bat`. O `gerar_exe.bat` cria o executável no seu computador.

## Uso

| Atalho | Função |
|---|---|
| F9 | Gravar / terminar gravação |
| F10 | Reproduzir / pausar / continuar |
| F8 | Parar tudo |

Os atalhos funcionam com qualquer janela em foco, não entram na gravação e podem ser trocados em **Opções → Atalhos**.

- **Reordenar:** arraste as linhas ou use Alt+↑ / Alt+↓.
- **Editar:** duplo clique na linha. Na coluna **Espera antes** e em **Comentário**, edita direto na tabela.
- **Esperas:** cada ação tem sua "espera antes"; há também a ação **Esperar**, com variação aleatória opcional. Ctrl+T muda a espera de várias linhas de uma vez.
- **Repetir um trecho:** selecione as linhas e pressione Ctrl+R.
- **Pular uma ação:** desmarque a caixa da linha.
- **Nova gravação:** entra depois da linha selecionada, ou no fim.
- **Tempo depois da última ação:** não é gravado; use "Entre repetições".

## Limitações

- Programas abertos como administrador só recebem a macro se o Loopix também estiver como administrador.
- As posições são pixels da tela: mudar resolução, escala ou lugar da janela desloca os cliques.
- Senhas digitadas durante a gravação ficam legíveis no arquivo `.macro`.
- Alguns jogos ignoram ou proíbem entrada simulada.

## Código

| Arquivo | Papel |
|---|---|
| `loopix/actions.py` | Tipos de ação. Um tipo novo registrado aqui já aparece no menu, no formulário e no arquivo |
| `loopix/recorder.py` | Eventos brutos → ações |
| `loopix/player.py` | Reprodução, loops, pausa e parada |
| `loopix/backend.py` | Captura e envio pelo sistema |
| `loopix/ui/` | Interface |

Testes: `python -m pytest tests`
