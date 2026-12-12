<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ value: number | null; limit: number; hardLimit: number }>();

const MIN = 30;
const MAX = 100;
const CX = 120;
const CY = 120;
const R = 88;
const START = 135; // degrees, bottom-left; the dial sweeps 270 degrees clockwise
const SWEEP = 270;

const clamp = (n: number) => Math.min(1, Math.max(0, n));
const frac = (v: number) => clamp((v - MIN) / (MAX - MIN));
const angle = (v: number) => START + SWEEP * frac(v);
const pt = (a: number, r = R) => {
  const rad = (a * Math.PI) / 180;
  return { x: CX + r * Math.cos(rad), y: CY + r * Math.sin(rad) };
};
const arc = (a0: number, a1: number, r = R) => {
  const s = pt(a0, r);
  const e = pt(a1, r);
  return `M ${s.x.toFixed(2)} ${s.y.toFixed(2)} A ${r} ${r} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${e.x.toFixed(2)} ${e.y.toFixed(2)}`;
};

const track = arc(START, START + SWEEP);
const level = computed<"cool" | "warm" | "hot">(() => {
  if (props.value === null) return "cool";
  if (props.value >= props.limit) return "hot";
  if (props.value >= props.limit - 10) return "warm";
  return "cool";
});
defineExpose({ level });

const color = computed(() => ({ cool: "#34d399", warm: "#fbbf24", hot: "#f87171" })[level.value]);
const progress = computed(() => (props.value === null ? 0 : frac(props.value) * 100));

const zones = computed(() => [
  { d: arc(angle(MIN), angle(props.limit - 10), R + 13), c: "#34d399" },
  { d: arc(angle(props.limit - 10), angle(props.limit), R + 13), c: "#fbbf24" },
  { d: arc(angle(props.limit), angle(MAX), R + 13), c: "#f87171" },
]);

const tick = (v: number) => {
  const a = angle(v);
  const p0 = pt(a, R - 12);
  const p1 = pt(a, R + 19);
  const lab = pt(a, R + 31);
  return { x1: p0.x, y1: p0.y, x2: p1.x, y2: p1.y, lx: lab.x, ly: lab.y };
};
const limitTick = computed(() => tick(props.limit));
const hardTick = computed(() => tick(props.hardLimit));
</script>

<template>
  <svg viewBox="0 0 240 232" class="mx-auto w-full max-w-sm" role="img" :aria-label="`${value === null ? '--' : Math.round(value)} °C`">
    <path :d="track" fill="none" stroke="#27272a" stroke-width="14" stroke-linecap="round" />
    <path v-for="z in zones" :key="z.c" :d="z.d" fill="none" :stroke="z.c" stroke-width="2.5" opacity="0.55" />
    <path
      :d="track"
      fill="none"
      :stroke="color"
      stroke-width="14"
      stroke-linecap="round"
      pathLength="100"
      :stroke-dasharray="`${progress} 100`"
      class="gauge-progress"
    />
    <g stroke="#a1a1aa" stroke-width="1.5">
      <line :x1="limitTick.x1" :y1="limitTick.y1" :x2="limitTick.x2" :y2="limitTick.y2" />
      <line :x1="hardTick.x1" :y1="hardTick.y1" :x2="hardTick.x2" :y2="hardTick.y2" stroke="#f87171" />
    </g>
    <g font-size="9" fill="#a1a1aa" text-anchor="middle" dominant-baseline="middle">
      <text :x="limitTick.lx" :y="limitTick.ly">{{ Math.round(limit) }}</text>
      <text :x="hardTick.lx" :y="hardTick.ly" fill="#f87171">{{ Math.round(hardLimit) }}</text>
    </g>
  </svg>
</template>

<style scoped>
.gauge-progress {
  transition: stroke-dasharray 0.7s cubic-bezier(0.22, 1, 0.36, 1), stroke 0.4s;
}
</style>
