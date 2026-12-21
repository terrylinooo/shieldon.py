# Drivers de CAPTCHA

[Toda a documentação](README.md)

Um visitante desafiado vê uma página com um CAPTCHA. Resolvê-lo suspende o
banimento temporário e zera as contagens dos filtros, de modo que a próxima
requisição passa. Esta página compara os drivers, explica como os drivers
auto-hospedados guardam seus tokens e trata em detalhes da prova de trabalho e
do quebra-cabeça deslizante: o que cada um comprova, o que não impede e quanto
custa.

## Como escolher um driver {#choosing-a-driver}

Passe ao `Guard` o driver que um visitante desafiado resolve, junto com o
`ResolveChallenge` que verifica as respostas:

| Driver | O que o visitante faz | Terceiro |
|---|---|---|
| `ImageCaptcha` | Digita os caracteres de uma imagem. | Nenhum. |
| `ProofOfWorkCaptcha` | Nada: o navegador trabalha por um instante e envia o formulário sozinho. | Nenhum. |
| `SliderCaptcha` | Arrasta uma peça de quebra-cabeça até o encaixe de uma imagem (ou usa as setas do teclado). | Nenhum. |
| `ReCaptcha`, `ReCaptchaV3` | Marca a caixa de seleção do Google, ou nada (a v3 atribui uma pontuação em segundo plano). | Google. |
| `Turnstile` | Normalmente nada; a Cloudflare decide. | Cloudflare. |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- Os drivers de imagem e de quebra-cabeça deslizante desenham suas imagens com
  um pequeno codificador PNG da biblioteca padrão; não há nada para instalar.
- Com o `ReCaptchaV3`, um visitante com pontuação abaixo de `min_score` (0.5)
  não tem um quebra-cabeça como alternativa e continua vendo "a verificação
  falhou" até o banimento expirar; portanto, não dependa só dele em páginas
  que as pessoas precisam acessar.
- Os scripts dos provedores precisam ser permitidos pela sua
  Content-Security-Policy; passe o seu nonce nas `FormOptions` que
  `Guard(form_options=...)` retorna (veja
  [Configuração](configuration.md#the-pages-visitors-see)).
- Para adicionar um driver próprio, veja
  [Extensão](extending.md#your-own-captcha).

## O formulário de desafio {#the-challenge-form}

O formulário do middleware envia um POST para `/shieldon/challenge` (abaixo do
ponto de montagem da aplicação; `Guard(challenge_path=...)` o altera) com a
página de retorno no campo `return`, e redireciona para lá depois que o
desafio é resolvido. O próprio middleware responde a esse POST sem
inspecioná-lo, como faz a rota de desafio do pacote PHP, de modo que uma
resposta nunca conta contra o visitante (nem nos filtros, nem no escalonamento)
e nunca é registrada como visita bloqueada. Não é necessária sessão nem token
CSRF: ele só age para o IP que fez a requisição, e só depois de um CAPTCHA
resolvido.

Cada resposta custa ao servidor uma verificação; os tokens dos drivers
auto-hospedados valem para uma tentativa, e o limite de erros do quebra-cabeça
deslizante (abaixo) segura um cliente depois de algumas respostas erradas. O
pacote PHP limita sua rota de desafio a 10 respostas por minuto; o middleware
não consegue fazer isso, então, para limitar com que frequência um cliente pode
responder, configure um rate limit para requisições POST ao caminho de desafio
no seu proxy (o `limit_req` do nginx, por exemplo).

## Tokens auto-hospedados {#self-hosted-tokens}

Os três drivers auto-hospedados não mantêm sessão: o formulário carrega um
token vinculado ao IP do visitante, válido para uma tentativa e consumido no
armazenamento de contadores. Ele é assinado com o `secret` que você passa ao
driver, de pelo menos 16 bytes, mantido no servidor. Em vários servidores,
cada um precisa do mesmo segredo e do mesmo armazenamento de contadores; veja
[Execução em vários servidores](several-servers.md).

## Prova de trabalho {#proof-of-work}

A prova de trabalho (`ProofOfWorkCaptcha`) segue o espírito do
[ALTCHA](https://altcha.org/): a página publica o SHA-256 de um salt aleatório
e de um número secreto, e um script no navegador testa números até
encontrá-lo e então envia o formulário; o servidor verifica a resposta com um
único hash. O script fica inline na página, inclusive em páginas HTTP; não há
arquivo externo, cookie nem rastreamento.

- O que ela comprova é que o cliente executa JavaScript; gastar CPU não é o
  objetivo. Um resolvedor automatizado (a mesma busca em código nativo) paga
  alguns milissegundos por token, e resolver suspende o desafio e zera as
  contagens dos filtros, então esse cliente só é contido por um rate limit nas
  respostas; o escalonamento também não o pega. Para barrar scrapers, use
  `ImageCaptcha`, `Turnstile` ou `ReCaptcha`.
- `max_number` define a dificuldade, a quantidade máxima de números que o
  navegador testa (de 1.000 a 10.000.000). No pior caso, com o padrão de
  250.000: cerca de 0,3 segundo no Chrome para desktop, de 1 a 1,5 segundo em
  um celular intermediário e cerca de 3 em um modelo antigo de entrada; a média
  é metade disso. Dobrar `max_number` dobra todos esses tempos.
- Com uma Content-Security-Policy, passe o nonce dela em `FormOptions`, ou o
  script será bloqueado. O CAPTCHA de imagem não precisa de script.
- Depois de uma tentativa falha, ele espera que o visitante pressione o botão
  em vez de enviar o formulário sozinho.

## Quebra-cabeça deslizante {#slider-puzzle}

O quebra-cabeça deslizante (`SliderCaptcha`) segue a interação do
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): um encaixe em
forma de peça de quebra-cabeça é recortado de uma imagem, e o visitante
arrasta a peça até ele com o mouse, o dedo ou uma caneta, ou a move com as
setas do teclado e pressiona Enter ou o botão. Ao soltar, a alça é travada e o
formulário é enviado um instante depois; nada indica aprovação antes de o
servidor verificar.

### O que ele não impede {#what-it-does-not-stop}

A vantagem dele sobre o CAPTCHA de imagem é a usabilidade em telas sensíveis
ao toque, nada mais:

- **Chute às cegas.** Um script que nunca olha para a imagem, enviando
  qualquer x ao alcance, acerta (2 x tolerance + 1) / posições das suas
  tentativas: cerca de 5% com os padrões. O driver recusa configurações acima
  de 6% (`MAX_BLIND_RATE`). Cada acerto suspende o desafio e zera as
  contagens.
- **Encontrar o encaixe.** Ele está claramente visível na imagem. O
  sombreamento do encaixe muda a cada renderização, o que frustra uma
  comparação com múltiplo fixo; template matching, detecção de bordas ou um
  modelo de visão ainda o encontram. Um chamariz mais fraco, de outro formato,
  pode ser recortado à direita dele: isso faz as pessoas olharem para o
  formato e não acrescenta nada contra máquinas.
- **Arrastos falsificados.** As verificações do arrasto (pelo menos
  `min_duration` ms, 300 por padrão; um rastro do ponteiro que não seja uma
  linha perfeitamente reta a velocidade constante) são feitas pelo navegador
  do visitante, e uma resposta pelo teclado não tem rastro algum, então um bot
  pode enviar o que passar. Elas aumentam o custo de um script, nada mais.

### O limite de erros {#the-miss-limit}

O que contém um script é o **limite de erros**: depois de `max_misses`
respostas erradas (3), um cliente, contado do mesmo jeito que os filtros contam
(um endereço IPv4 ou uma rede IPv6 de `ipv6_prefix` bits), espera até
`miss_window` segundos (600), e o formulário dele informa quantos minutos.
Cada resposta consome sua tentativa ao chegar, antes de ser verificada, então
respostas enviadas ao mesmo tempo também contam. Só contam respostas com um
token autêntico, para que ninguém consiga bloquear outro endereço. Para
scrapers, use `Turnstile` ou `ReCaptcha`.

O custo do limite de erros: **todos atrás de um mesmo endereço são um único
cliente.** Visitantes no NAT de uma operadora, em um escritório ou na /64 de
uma escola o compartilham; quando um deles erra três vezes, todo visitante
desafiado ali espera até dez minutos. Aumente `max_misses`, encurte
`miss_window` (de 60 a 86.400), defina `max_misses=0` para desativar o limite
ou escolha outro driver para um site com muitos visitantes atrás de endereços
compartilhados.

### Verificação de uma resposta {#checking-an-answer}

Só o x é secreto, e ele nunca sai do servidor: o token carrega um HMAC dele, e
o servidor verifica o x enviado e os pixels dentro de `tolerance` (4, de 1 a
10) em torno dele. Uma resposta por token, certa ou errada.

### Tamanho, imagens e custo {#size-pictures-and-cost}

A imagem tem `width` por `height` (320 por 160; de 200 a 640 por 100 a 400
pixels) e a peça tem `piece_size` (50; de 30 a 80). Cada `form()` desenha duas
imagens PNG em Python puro, inline como URIs `data:`: a imagem (256 cores) e a
peça.

`backgrounds` aceita imagens PNG suas (no máximo 12 megapixels; cerca do dobro
do tamanho do quebra-cabeça é suficiente), recortadas para caber. O primeiro
uso de uma imagem grande a decodifica; uma cópia redimensionada para o dobro do
quebra-cabeça é mantida no processo e, com `cache_directory`, em disco,
legível somente pelo dono, para que um novo worker não precise decodificá-la
de novo. O diretório é criado se não existir e precisa ter permissão de escrita
para o usuário do site.

### Estilos e acessibilidade {#styles-and-accessibility}

- A imagem é reduzida junto com a página. Os estilos dela vêm de `styles()` (o
  driver implementa `HasStyles`), que o middleware coloca no `<head>` da
  página de desafio; uma página sua precisa deles no próprio `<style>`. Assim
  como na prova de trabalho, uma CSP precisa do nonce.
- A alça é um `role="slider"` com o seu valor, as instruções de teclado dela
  são lidas em voz alta quando ela recebe o foco, e cada movimento pelo
  teclado ativa o botão do formulário. Um visitante que não consegue ver a
  imagem não consegue resolvê-lo: ofereça uma forma de contato na sua página
  de desafio ou escolha outro driver.

## Veja também {#see-also}

- [Como funciona](how-it-works.md#bans): o banimento temporário que um CAPTCHA suspende.
- [Middleware e frameworks](middleware.md#what-the-middleware-answers):
  a página de desafio.
- [Extensão](extending.md#your-own-captcha): um driver próprio.
