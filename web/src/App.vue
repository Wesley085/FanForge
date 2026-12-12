<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { ApiError, getStatus, loadToken, setAuto, setFans, type Status } from "./api";
import Gauge from "./components/Gauge.vue";
import HistoryChart from "./components/HistoryChart.vue";
import { errorText, lang, setLang, t, type Key } from "./i18n";

const token = ref(loadToken());
const status = ref<Status | null>(null);
const offline = ref(false);
const apiError = ref("");
const message = ref("");
const messageIsError = ref(false);
const busy = ref(false);

// The sliders are a draft. Until the user touches them they mirror the daemon: the
// requested speeds in custom mode, a neutral starting point in automatic mode.
const DEFAULT_MANUAL = 50;
const cpu = ref(DEFAULT_MANUAL);
const gpu = ref(DEFAULT_MANUAL);
const linked = ref(true);
const dirty = ref(false);

const history = ref<number[]>([]);
const HISTORY_MAX = 90; // 3 minutes at one sample every 2 s

let timer: number | undefined;
let toast: number | undefined;

function syncSliders() {
  if (dirty.value || !status.value) return;
  const s = status.value;
  cpu.value = s.auto ? DEFAULT_MANUAL : s.requested.cpu;
  gpu.value = s.auto ? DEFAULT_MANUAL : s.requested.gpu;
}
function discard() {
  dirty.value = false;
  syncSliders();
}
function onCpu() {
  dirty.value = true;
  if (linked.value) gpu.value = cpu.value;
}
function onGpu() {
  dirty.value = true;
  if (linked.value) cpu.value = gpu.value;
}

function say(text: string, isError: boolean) {
  message.value = text;
  messageIsError.value = isError;
  clearTimeout(toast);
  toast = window.setTimeout(() => (message.value = ""), 4000);
}

async function refresh() {
  try {
    status.value = await getStatus(token.value);
    offline.value = false;
    apiError.value = "";
    syncSliders();
    const p = status.value.coretemp_pkg;
    if (p !== null) {
      history.value.push(p);
      if (history.value.length > HISTORY_MAX) history.value.shift();
    }
  } catch (e) {
    if (e instanceof ApiError && e.code !== "offline") {
      offline.value = false;
      apiError.value = errorText(e.code);
    } else {
      offline.value = true;
    }
  }
}

async function run(action: () => Promise<Status>) {
  busy.value = true;
  try {
    status.value = await action();
    dirty.value = false;
    syncSliders();
    say(t("ok"), false);
  } catch (e) {
    say(e instanceof ApiError ? errorText(e.code) : errorText("unknown"), true);
    await refresh();
  } finally {
    busy.value = false;
  }
}

const goAuto = () => run(() => setAuto(token.value));
const goMax = () => run(() => setFans(token.value, 100, 100));
const apply = () => run(() => setFans(token.value, cpu.value, gpu.value));

const temp = computed(() => status.value?.coretemp_pkg ?? null);
const level = computed<"cool" | "warm" | "hot">(() => {
  const s = status.value;
  if (temp.value === null || !s) return "cool";
  if (temp.value >= s.limit_c) return "hot";
  if (temp.value >= s.limit_c - 10) return "warm";
  return "cool";
});
const levelText = computed(() => t(`level_${level.value}` as Key));
const levelClass = computed(() => ({ cool: "text-emerald-300", warm: "text-amber-300", hot: "text-red-400" })[level.value]);

const isMax = computed(
  () => !!status.value && !status.value.auto && status.value.requested.cpu === 100 && status.value.requested.gpu === 100,
);
const mode = computed<"auto" | "max" | "manual">(() =>
  !status.value || status.value.auto ? "auto" : isMax.value ? "max" : "manual",
);

// Whether this page may change anything: it needs a token AND the daemon must accept it (it does not after a
// reboot, when a new token is made).
const access = computed<"ok" | "none" | "expired">(() => {
  if (!token.value) return "none";
  return status.value && !status.value.writable ? "expired" : "ok";
});
const canWrite = computed(() => access.value === "ok" && !busy.value && !offline.value);

const COMMAND = "sudo fanforge url";
const copied = ref(false);
async function copyCommand() {
  try {
    await navigator.clipboard.writeText(COMMAND);
    copied.value = true;
    setTimeout(() => (copied.value = false), 2000);
  } catch {
    /* clipboard blocked: the command is visible and selectable */
  }
}

// Pasting a fresh address into this very tab only changes the #fragment: the page is not reloaded, so pick the
// new token up here.
function onHashChange() {
  const fresh = loadToken();
  if (fresh && fresh !== token.value) {
    token.value = fresh;
    message.value = "";
    refresh();
  }
}

onMounted(() => {
  window.addEventListener("hashchange", onHashChange);
  refresh();
  timer = window.setInterval(refresh, 2000);
});
onBeforeUnmount(() => {
  window.removeEventListener("hashchange", onHashChange);
  clearInterval(timer);
  clearTimeout(toast);
});
</script>

<template>
  <div class="min-h-screen bg-[radial-gradient(60%_50%_at_50%_-10%,rgba(52,211,153,0.10),transparent)]">
    <main class="mx-auto max-w-5xl space-y-6 px-5 py-8">
      <!-- Header -->
      <header class="flex flex-wrap items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <img src="/favicon.svg" alt="" width="40" height="40" class="h-10 w-10 rounded-xl" />
          <div>
            <h1 class="text-xl font-semibold tracking-tight">FanForge</h1>
            <p class="text-sm text-zinc-400">{{ t("tagline") }}</p>
          </div>
        </div>

        <div class="flex items-center gap-3 text-sm">
          <span
            class="inline-flex items-center gap-2 rounded-full px-3 py-1 ring-1"
            :class="offline ? 'bg-red-500/10 text-red-300 ring-red-500/30' : 'bg-emerald-500/10 text-emerald-300 ring-emerald-500/30'"
          >
            <span class="h-2 w-2 rounded-full" :class="offline ? 'bg-red-400' : 'bg-emerald-400'" />
            {{ offline ? t("offlineShort") : t("connected") }}
          </span>
          <span
            v-if="status && access !== 'ok'"
            class="rounded-full px-3 py-1 ring-1"
            :class="access === 'expired' ? 'bg-amber-500/10 text-amber-200 ring-amber-500/30' : 'bg-zinc-800 text-zinc-300 ring-white/10'"
          >
            {{ access === "expired" ? t("sessionExpired") : t("readOnly") }}
          </span>
          <div class="inline-flex overflow-hidden rounded-full ring-1 ring-white/10" role="group" aria-label="Language">
            <button
              v-for="l in (['en', 'pt'] as const)"
              :key="l"
              class="px-3 py-1 text-xs font-semibold uppercase transition-colors"
              :class="lang === l ? 'bg-zinc-100 text-zinc-900' : 'text-zinc-400 hover:text-zinc-100'"
              :aria-pressed="lang === l"
              @click="setLang(l)"
            >
              {{ l }}
            </button>
          </div>
        </div>
      </header>

      <p v-if="offline" class="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">{{ t("offline") }}</p>
      <p v-else-if="apiError" class="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-100">{{ apiError }}</p>
      <p v-else-if="!status" class="text-sm text-zinc-400">{{ t("connecting") }}</p>

      <section
        v-if="status && access !== 'ok'"
        class="rounded-2xl border p-5 text-sm"
        :class="access === 'expired' ? 'border-amber-500/30 bg-amber-500/10 text-amber-50' : 'border-white/10 bg-zinc-900/60 text-zinc-200'"
        role="status"
      >
        <p class="font-medium">{{ access === "expired" ? t("tokenExpired") : t("noToken") }}</p>
        <p class="mt-3 text-zinc-300">{{ t("tokenHow") }}</p>
        <div class="mt-2 flex flex-wrap items-center gap-3">
          <code class="rounded-lg bg-black/40 px-3 py-2 font-mono text-emerald-300 select-all">{{ COMMAND }}</code>
          <button class="rounded-lg bg-zinc-800 px-3 py-2 text-xs font-semibold ring-1 ring-white/10 hover:bg-zinc-700" @click="copyCommand">
            {{ copied ? t("copied") : t("copy") }}
          </button>
        </div>
        <p class="mt-2 text-zinc-300">{{ t("tokenThenOpen") }}</p>
      </section>

      <div v-if="status" class="grid gap-6 lg:grid-cols-5">
        <!-- Gauge -->
        <section class="rounded-2xl border border-white/5 bg-zinc-900/60 p-6 lg:col-span-3">
          <div class="text-xs font-medium uppercase tracking-wider text-zinc-400">{{ t("cpuPackage") }}</div>
          <div class="relative mt-2">
            <Gauge :value="temp" :limit="status.limit_c" :hard-limit="status.hard_limit_c" />
            <div class="pointer-events-none absolute inset-0 grid place-items-center pb-6 text-center">
              <div>
                <div class="text-6xl font-semibold tabular-nums leading-none" :class="levelClass">
                  {{ temp === null ? "--" : Math.round(temp) }}<span class="align-top text-2xl">{{ t("celsius") }}</span>
                </div>
                <div class="mt-2 text-sm font-medium" :class="levelClass">{{ levelText }}</div>
              </div>
            </div>
          </div>
          <dl class="mt-2 grid grid-cols-3 gap-3 border-t border-white/5 pt-4 text-center text-sm">
            <div>
              <dt class="text-xs text-zinc-500">{{ t("limit") }}</dt>
              <dd class="tabular-nums text-zinc-200">{{ Math.round(status.limit_c) }}{{ t("celsius") }}</dd>
            </div>
            <div>
              <dt class="text-xs text-zinc-500">{{ t("hardLimit") }}</dt>
              <dd class="tabular-nums text-zinc-200">{{ Math.round(status.hard_limit_c) }}{{ t("celsius") }}</dd>
            </div>
            <div>
              <dt class="text-xs text-zinc-500">{{ t("driver") }}</dt>
              <dd class="text-zinc-200">{{ status.driver_version ?? "-" }}</dd>
            </div>
          </dl>
          <div class="mt-4 flex flex-wrap items-center gap-2 text-xs text-zinc-400">
            <span>{{ t("sensors") }}</span>
            <span v-for="(s, i) in status.acer_temps" :key="i" class="rounded-md bg-zinc-800 px-2 py-1 tabular-nums text-zinc-200">
              {{ Math.round(s) }}{{ t("celsius") }}
            </span>
          </div>
        </section>

        <!-- Fan mode -->
        <section class="space-y-5 rounded-2xl border border-white/5 bg-zinc-900/60 p-6 lg:col-span-2">
          <div>
            <div class="text-xs font-medium uppercase tracking-wider text-zinc-400">{{ t("fanMode") }}</div>
            <div class="mt-1 text-2xl font-semibold">{{ t(`mode_${mode}` as Key) }}</div>
            <p class="mt-1 text-sm text-zinc-400">
              <template v-if="mode === 'manual'">CPU {{ status.requested.cpu }}% &middot; GPU {{ status.requested.gpu }}%</template>
              <template v-else>{{ t(mode === 'auto' ? 'modeAutoHint' : 'modeMaxHint') }}</template>
            </p>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <button
              class="rounded-xl px-4 py-3 text-sm font-semibold ring-1 transition disabled:cursor-not-allowed disabled:opacity-40"
              :class="mode === 'auto' ? 'bg-emerald-500 text-emerald-950 ring-emerald-300' : 'bg-zinc-800 text-zinc-100 ring-white/10 hover:bg-zinc-700'"
              :disabled="!canWrite"
              :aria-pressed="mode === 'auto'"
              @click="goAuto"
            >
              {{ t("btnAuto") }}
            </button>
            <button
              class="rounded-xl px-4 py-3 text-sm font-semibold ring-1 transition disabled:cursor-not-allowed disabled:opacity-40"
              :class="mode === 'max' ? 'bg-red-500 text-red-950 ring-red-300' : 'bg-zinc-800 text-zinc-100 ring-white/10 hover:bg-zinc-700'"
              :disabled="!canWrite"
              :aria-pressed="mode === 'max'"
              @click="goMax"
            >
              {{ t("btnMax") }}
            </button>
          </div>

          <div class="space-y-4 border-t border-white/5 pt-5">
            <div>
              <div class="text-sm font-medium">{{ t("customSpeed") }}</div>
              <p class="text-xs text-zinc-500">{{ status.auto ? t("hintAuto") : t("hintManual") }}</p>
            </div>
            <label class="block text-sm">
              <span class="mb-1 flex items-center justify-between text-zinc-300">
                <span>{{ t("cpuFan") }}</span>
                <span class="rounded-md bg-zinc-800 px-2 py-0.5 text-xs tabular-nums">{{ cpu }}%</span>
              </span>
              <input v-model.number="cpu" type="range" min="0" max="100" step="5" class="w-full accent-emerald-400" :disabled="!canWrite" @input="onCpu" />
            </label>
            <label class="block text-sm">
              <span class="mb-1 flex items-center justify-between text-zinc-300">
                <span>{{ t("gpuFan") }}</span>
                <span class="rounded-md bg-zinc-800 px-2 py-0.5 text-xs tabular-nums">{{ gpu }}%</span>
              </span>
              <input v-model.number="gpu" type="range" min="0" max="100" step="5" class="w-full accent-emerald-400" :disabled="!canWrite" @input="onGpu" />
            </label>
            <label class="flex items-center gap-2 text-sm text-zinc-300">
              <input v-model="linked" type="checkbox" class="accent-emerald-400" /> {{ t("linked") }}
            </label>
            <div class="flex gap-3">
              <button class="rounded-xl bg-sky-500 px-4 py-2 text-sm font-semibold text-sky-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-40" :disabled="!canWrite || !dirty" @click="apply">
                {{ t("apply") }}
              </button>
              <button v-if="dirty" class="rounded-xl bg-zinc-800 px-4 py-2 text-sm font-semibold ring-1 ring-white/10 hover:bg-zinc-700" :disabled="busy" @click="discard">
                {{ t("discard") }}
              </button>
            </div>
            <p v-if="message" class="text-sm" :class="messageIsError ? 'text-red-300' : 'text-emerald-300'" role="status">{{ message }}</p>
          </div>

          <p class="border-t border-white/5 pt-4 text-xs text-zinc-500">{{ t("persistNote") }}</p>
        </section>

        <!-- History -->
        <section class="rounded-2xl border border-white/5 bg-zinc-900/60 p-6 lg:col-span-5">
          <div class="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-400">{{ t("history") }}</div>
          <HistoryChart :points="history" :limit="status.limit_c" :max="HISTORY_MAX" />
        </section>
      </div>
    </main>
  </div>
</template>
