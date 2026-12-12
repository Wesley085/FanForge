<p align="center">
  <img src="branding/logo.png" alt="FanForge" width="420">
</p>

# FanForge

Controle de ventoinhas e monitoramento para notebooks **Acer Nitro** no Linux — uma alternativa open source ao NitroSense.

[English](README.md) | Português (pt-BR)

<p align="center">
  <img src="docs/img/panel.png" alt="O painel web do FanForge: medidor de temperatura da CPU, modo e velocidade das fans, histórico de temperatura" width="820">
</p>
<p align="center"><sub>O painel web (dados de exemplo).</sub></p>

> **Status: experimental (v0.1).** Validado em um único modelo, o **Nitro AN515-54**
> (Zorin OS 18, kernel 7.0). Use por sua conta e risco.

## Por quê

O Linux não tem NitroSense. Em muitos Nitro as ventoinhas ficam no automático da BIOS, e não há como
ver a parte térmica ou mudar o comportamento das fans sem reiniciar no Windows.

## Como funciona

O FanForge **não é um driver de kernel e não é um fork**. É um programa separado que conversa com o
módulo comunitário [Linuwu-Sense](https://github.com/PXDiv/Div-Linuwu-Sense) (GPL-3.0, de terceiros)
pelo sysfs:

```
 interface web (Vue) --HTTP 127.0.0.1--> daemon Python --sysfs--> Linuwu-Sense --WMI--> BIOS/EC
```

- `daemon/` — lê sensores, aplica as regras de segurança e controla as fans. Python 3.11+, só biblioteca padrão.
- `web/` — interface web local (Vue 3 + Vite + Tailwind), servida pelo daemon; veja `web/README.md`.
- O módulo de kernel é instalado à parte. O FanForge não usa o `make install` dele.

## Status

| Recurso | Estado |
|---|---|
| Carregar o driver no AN515-54 | Funciona (com `nitro_v4=1`) |
| Driver no boot (DKMS, volta ao `acer_wmi` se falhar) | Funciona (verificado no AN515-54: os dois serviços sobem sozinhos após um reboot); falta confirmar a recompilação do módulo numa atualização de kernel |
| Fan em automático / intermediário / máximo | Funciona (40, 60, 80 e 100 % confirmados de ouvido) |
| Voltar ao automático | Funciona (é preciso enviar `0,0` explícito; também é feito quando o serviço para ou é morto) |
| Leitura de temperatura | Funciona (`coretemp` como referência, mais os sensores do driver) |
| Painel web (gauge, modos, velocidade personalizada, histórico) | Funciona |
| Serviço systemd | Funciona (verificado no AN515-54) |
| RPM das fans | Inutilizável: o valor do driver é falso neste modelo |
| Curvas e presets de fan (Silencioso, Equilibrado) | Planejado: precisa de calibração antes |

## Requisitos

- Um notebook Acer Nitro suportado pelo Linuwu-Sense (veja [Hardware suportado](#hardware-suportado))
- Linux com os headers do kernel instalados e Secure Boot desligado (ou módulo assinado)
- Python 3.11 ou mais novo
- Root, para escrever velocidades de fan (a leitura não precisa)
- Para o início rápido abaixo: `dkms` e um Node.js atual (o Node só para gerar o painel uma vez; testado com o 24)

## Instalação

### Início rápido: serviço e driver no boot

No Debian/Ubuntu/Zorin, antes: `sudo apt install dkms build-essential linux-headers-$(uname -r)`.
Rode o resto a partir da raiz do repositório.

```bash
# 1. o código do driver, no commit com o qual o FanForge foi testado (o DKMS compila; nunca rode o `make install` dele)
git clone https://github.com/PXDiv/Div-Linuwu-Sense ~/src/Div-Linuwu-Sense
git -C ~/src/Div-Linuwu-Sense checkout a02ef398ea04c6a478a590e727683f831e6e08d8

# 2. o painel web (uma vez)
(cd web && npm install --ignore-scripts && npm run build)

# 3. o driver pelo DKMS e depois o serviço
sudo packaging/install-driver.sh --source ~/src/Div-Linuwu-Sense
sudo packaging/install.sh

# 4. inicie (isso também troca o acer_wmi pelo driver, e volta atrás se falhar) e pegue o endereço do painel
sudo systemctl start fanforge
sudo fanforge url
```

Abra o endereço que o `fanforge url` imprime. Para iniciar os dois a cada boot:
`sudo systemctl enable fanforge-driver fanforge`. Para remover tudo: `sudo packaging/uninstall.sh` e
`sudo packaging/uninstall-driver.sh`. Mais detalhes e uma lista de problemas comuns:
[docs/INSTALL.md](docs/INSTALL.md) e [docs/DRIVER.md](docs/DRIVER.md) (em inglês).

### Experimentar sem instalar nada

O FanForge precisa do módulo Linuwu-Sense carregado. Compile sem instalar e carregue só na sessão atual:

```bash
git clone https://github.com/PXDiv/Div-Linuwu-Sense ~/src/Div-Linuwu-Sense
cd ~/src/Div-Linuwu-Sense
git checkout a02ef398ea04c6a478a590e727683f831e6e08d8   # commit com o qual o FanForge foi testado
make all                                                # só compila, NÃO rode `make install`

sudo rmmod acer_wmi
sudo insmod src/linuwu_sense.ko nitro_v4=1
```

Para desfazer a qualquer momento:

```bash
sudo rmmod linuwu_sense && sudo modprobe acer_wmi
```

Leia o código-fonte do driver antes de carregar: é código de kernel de terceiros que chama métodos WMI
de baixo nível. O `make install` cria um `blacklist acer_wmi` permanente, uma unit do systemd e um grupo,
por isso é evitado aqui.

## Uso

```bash
cd daemon
python3 -m fanforge status                       # temperaturas e estado (somente leitura, sem root)
sudo python3 -m fanforge set 60 60 --for 30      # 60 % por 30 s e volta ao automático
sudo python3 -m fanforge auto                    # força o modo automático
sudo python3 -m fanforge serve                   # API local e painel web em 127.0.0.1:8765
```

### O painel web

O `serve` imprime o endereço do painel. Quando o FanForge roda como serviço, use `sudo fanforge url`. O endereço
termina com `#token=...`: o token é o que permite alterações, fica no fragmento da URL (nunca enviado ao servidor)
e no seu navegador, e vale até o próximo reboot. Sem ele o painel fica em somente leitura e avisa quando precisa de
um endereço novo.

> A velocidade manual fica gravada no **firmware** e sobrevive a descarregar o módulo. Prefira
> `--for N` e termine sempre com `auto`. O daemon (`serve`) restaura o automático sozinho ao iniciar
> e ao sair.

As mensagens saem em inglês por padrão e em português com `FANFORGE_LANG=pt` (ou quando o locale do
sistema é `pt_*`).

### API

| Método | Caminho | Observações |
|---|---|---|
| `GET` | `/api/status` | temperaturas, velocidade pedida, limites, versão do driver |
| `POST` | `/api/fan` | `{"cpu": 0-100, "gpu": 0-100}`; exige o token |
| `POST` | `/api/auto` | volta ao automático; exige o token |

Escritas exigem o cabeçalho `X-FanForge-Token` (o token é gravado em `/run/fanforge/token`, modo
`0600`). O `GET /api/status` também informa `writable`: se o token enviado na requisição é aceito.
Os erros são JSON: `{"error": "<código>", "message": "<texto>"}`.

## Segurança

- A temperatura do CPU vem em rajadas curtas (turbo): picos de uma amostra a ~90 °C são normais até
  com o notebook parado. Por isso os limites usam a **mediana de 3 leituras**, e o watchdog exige que a
  temperatura fique acima do limite por ~6 s.
- Acima de **80 °C** (estável) as velocidades manuais são recusadas e as fans voltam ao automático;
  acima de **95 °C** ele intervém na hora. Os dois valores são configuráveis, e `--hot-action max` força 100 %
  em vez de voltar ao automático (útil em cargas pesadas).
- O automático (`0,0`) é sempre permitido e é enviado explicitamente ao iniciar e ao sair.
- A API escuta só em loopback, valida o cabeçalho `Host` e exige token para escrever.
- Neste modelo, nunca confie no RPM nem no valor lido de volta de `fan_speed`.

## Hardware suportado

| Modelo | Estado |
|---|---|
| Acer Nitro AN515-54 | Testado: controle de fan e temperaturas funcionam |
| Outros modelos Nitro / Predator | Desconhecido. Relatos são bem-vindos |

Se você testar o FanForge em outro modelo, abra uma issue com o nome do modelo
(`cat /sys/class/dmi/id/product_name`), a versão da BIOS, o kernel, se o `nitro_sense/` apareceu e o
que você ouviu ao definir `100,100`, `60,60` e `0,0`.

## Desenvolvimento

```bash
cd daemon
PYTHONPATH=.:tests python3 -m unittest discover -s tests -v   # roda sem hardware
```

Os testes usam uma árvore sysfs falsa num diretório temporário (`tests/fakesys.py`).

```
daemon/fanforge/   acesso ao sysfs, regras de segurança, API HTTP, CLI, config, i18n
daemon/tests/      testes unitários com sysfs falso
experiments/       scripts de teste de velocidade e de estresse, e as execuções registradas
packaging/         unit systemd, instalador e driver no boot (veja docs/INSTALL.md, docs/DRIVER.md)
web/               interface Vue (gerada em web/dist)
branding/          fontes do logo e dos ícones; `python3 branding/make_icons.py` os regenera
```

Os scripts de `experiments/` mudam a velocidade das fans e (o de estresse) carregam a CPU. Leia o
cabeçalho de cada script antes de rodar. Os arquivos `.log` das primeiras execuções são a saída bruta,
sem edição, e estão em português.

## Documentação

A documentação técnica está em inglês:

- [Arquitetura](docs/ARCHITECTURE.md): componentes, API, fluxo de segurança
- [Segurança](docs/SECURITY.md): regras de segurança térmica e da API
- [Driver](docs/DRIVER.md): compilar e carregar o Linuwu-Sense sem `make install`, e no boot com DKMS
- [Instalar como serviço](docs/INSTALL.md): unit systemd, instalador, atualização, problemas comuns
- [Hardware de referência](docs/HARDWARE-AN515-54.md): o AN515-54 e sua interface sysfs
- [Experimentos](docs/EXPERIMENTS.md): o que foi medido e o que significa
- [Roadmap](docs/ROADMAP.md) e [rascunho do PR upstream](docs/PR-UPSTREAM.md)
- [Como contribuir](CONTRIBUTING.md) e [notas de handoff](docs/HANDOFF.md)
- [Software e licenças de terceiros](THIRD-PARTY.md) (em inglês)

## Aviso legal

O FanForge é um projeto independente e não oficial, sem vínculo com a Acer. "Acer", "Nitro",
"NitroSense" e "Predator" são marcas de seus respectivos donos e são citadas apenas para indicar
compatibilidade. O projeto não contém código, imagens nem outros materiais da Acer. Use por sua
conta e risco.

## Licença

GPL-3.0-or-later. Veja [LICENSE](LICENSE).
