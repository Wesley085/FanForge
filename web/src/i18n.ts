// English by default, Portuguese on request (the choice is remembered in this browser).
// API errors are translated by their stable `error` code, never by the daemon's message.
import { ref } from "vue";

const en = {
  tagline: "Fan control for Acer Nitro laptops",
  connected: "Connected",
  offlineShort: "Offline",
  readOnly: "Read-only",
  sessionExpired: "Session expired",
  cpuPackage: "CPU package",
  celsius: "°C",
  level_cool: "Normal",
  level_warm: "Warming up",
  level_hot: "Hot",
  limit: "Limit",
  hardLimit: "Hard limit",
  sensors: "Driver sensors",
  driver: "Driver",
  fanMode: "Fan mode",
  mode_auto: "Automatic",
  mode_manual: "Custom",
  mode_max: "Maximum",
  modeAutoHint: "The laptop firmware decides the speed.",
  modeManualHint: "Your requested speeds are active.",
  modeMaxHint: "Both fans are forced to 100 %.",
  btnAuto: "Automatic",
  btnMax: "Maximum",
  customSpeed: "Custom speed",
  hintAuto: "Pick a speed and press Apply to leave Automatic.",
  hintManual: "Adjust the sliders and press Apply to change the speed.",
  cpuFan: "CPU fan",
  gpuFan: "GPU fan",
  linked: "Keep CPU and GPU together",
  apply: "Apply",
  discard: "Discard",
  persistNote: "A custom speed stays in the laptop firmware until you go back to Automatic.",
  history: "Temperature history",
  historyRange: "last 3 minutes",
  now: "now",
  limitLabel: "limit",
  noToken: "This page is read-only: it has no access token yet.",
  tokenExpired:
    "This page's access token is no longer valid, usually because the computer was restarted. Controls are disabled until you open a fresh address.",
  tokenHow: "In a terminal run:",
  tokenThenOpen: "then open the address it prints (it ends with #token=...).",
  copy: "Copy",
  copied: "Copied",
  connecting: "Connecting to the daemon...",
  offline: "The daemon is not reachable. Is `fanforge serve` running?",
  ok: "Done.",
  err_driver_not_loaded: "The Linuwu-Sense driver is not loaded. See docs/DRIVER.md.",
  err_too_hot: "Too hot for a custom speed: the daemon refused it and protected the laptop.",
  err_invalid_token: "The token was rejected. See the notice above for how to get a new address.",
  err_invalid_origin: "The request was refused because it came from another origin.",
  err_invalid_input: "That value is not valid.",
  err_invalid_host: "The daemon refused this host name.",
  err_not_found: "Not found.",
  err_unknown: "Something went wrong.",
};

const pt: typeof en = {
  tagline: "Controle de ventoinhas para notebooks Acer Nitro",
  connected: "Conectado",
  offlineShort: "Offline",
  readOnly: "Somente leitura",
  sessionExpired: "Sessão expirada",
  cpuPackage: "Pacote da CPU",
  celsius: "°C",
  level_cool: "Normal",
  level_warm: "Esquentando",
  level_hot: "Quente",
  limit: "Limite",
  hardLimit: "Limite rígido",
  sensors: "Sensores do driver",
  driver: "Driver",
  fanMode: "Modo das fans",
  mode_auto: "Automático",
  mode_manual: "Personalizado",
  mode_max: "Máximo",
  modeAutoHint: "O firmware do notebook decide a velocidade.",
  modeManualHint: "As velocidades pedidas estão ativas.",
  modeMaxHint: "As duas fans estão forçadas a 100 %.",
  btnAuto: "Automático",
  btnMax: "Máximo",
  customSpeed: "Velocidade personalizada",
  hintAuto: "Escolha uma velocidade e clique em Aplicar para sair do Automático.",
  hintManual: "Ajuste os controles e clique em Aplicar para mudar a velocidade.",
  cpuFan: "Fan da CPU",
  gpuFan: "Fan da GPU",
  linked: "Manter CPU e GPU juntas",
  apply: "Aplicar",
  discard: "Descartar",
  persistNote:
    "Uma velocidade personalizada fica gravada no firmware do notebook até você voltar ao Automático.",
  history: "Histórico de temperatura",
  historyRange: "últimos 3 minutos",
  now: "agora",
  limitLabel: "limite",
  noToken: "Esta página está em somente leitura: ainda não tem um token de acesso.",
  tokenExpired:
    "O token de acesso desta página não vale mais, em geral porque o computador foi reiniciado. Os controles ficam desativados até você abrir um endereço novo.",
  tokenHow: "Em um terminal, rode:",
  tokenThenOpen: "e abra o endereço que ele imprime (termina com #token=...).",
  copy: "Copiar",
  copied: "Copiado",
  connecting: "Conectando ao daemon...",
  offline: "O daemon não responde. O `fanforge serve` está rodando?",
  ok: "Pronto.",
  err_driver_not_loaded: "O driver Linuwu-Sense não está carregado. Veja docs/DRIVER.md.",
  err_too_hot:
    "Quente demais para uma velocidade personalizada: o daemon recusou e protegeu o notebook.",
  err_invalid_token: "O token foi rejeitado. Veja o aviso acima para saber como obter um endereço novo.",
  err_invalid_origin: "A requisição foi recusada por vir de outra origem.",
  err_invalid_input: "Esse valor não é válido.",
  err_invalid_host: "O daemon recusou este nome de host.",
  err_not_found: "Não encontrado.",
  err_unknown: "Algo deu errado.",
};

export type Key = keyof typeof en;
export type Lang = "en" | "pt";

const STORE = "fanforge-lang";
function initial(): Lang {
  try {
    return localStorage.getItem(STORE) === "pt" ? "pt" : "en";
  } catch {
    return "en";
  }
}

export const lang = ref<Lang>(initial());
document.documentElement.lang = lang.value;

export function setLang(l: Lang) {
  lang.value = l;
  document.documentElement.lang = l;
  try {
    localStorage.setItem(STORE, l);
  } catch {
    /* private mode: keep it for this page only */
  }
}

const dict = () => (lang.value === "pt" ? pt : en);
export const t = (k: Key): string => dict()[k];
export const errorText = (code: string): string =>
  (dict() as Record<string, string>)[`err_${code}`] ?? dict().err_unknown;
