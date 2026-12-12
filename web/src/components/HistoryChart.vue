<script setup lang="ts">
import { computed } from "vue";
import { t } from "../i18n";

const props = defineProps<{ points: number[]; limit: number; max: number }>();

const W = 600;
const H = 120;
const TOP = 18; // room above the plot for the limit label
const LABEL_W = 34;
const PLOT_W = W - LABEL_W;

const range = computed(() => {
  const lo = Math.floor(Math.min(...props.points, 40) / 10) * 10;
  const hi = Math.ceil(Math.max(...props.points, props.limit) / 10) * 10;
  return { lo, hi: Math.max(hi, lo + 10) };
});
const y = (v: number) => TOP + H - ((v - range.value.lo) / (range.value.hi - range.value.lo)) * H;
// Latest sample on the right edge; the line grows leftwards as history builds up.
const x = (i: number) => LABEL_W + ((props.max - props.points.length + i) / (props.max - 1)) * PLOT_W;

const line = computed(() => props.points.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" "));
const area = computed(() => {
  if (props.points.length < 2) return "";
  const last = props.points.length - 1;
  return `${x(0).toFixed(1)},${TOP + H} ${line.value} ${x(last).toFixed(1)},${TOP + H}`;
});
const grid = computed(() => {
  const g: number[] = [];
  for (let v = range.value.lo; v <= range.value.hi; v += 10) g.push(v);
  return g;
});
</script>

<template>
  <svg :viewBox="`0 0 ${W} ${TOP + H + 18}`" class="h-40 w-full" role="img" :aria-label="t('history')">
    <defs>
      <linearGradient id="hist-fill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#34d399" stop-opacity="0.35" />
        <stop offset="1" stop-color="#34d399" stop-opacity="0" />
      </linearGradient>
    </defs>
    <g font-size="10" fill="#71717a">
      <template v-for="v in grid" :key="v">
        <line :x1="LABEL_W" :x2="W" :y1="y(v)" :y2="y(v)" stroke="#27272a" stroke-width="1" />
        <text :x="LABEL_W - 6" :y="y(v) + 3" text-anchor="end">{{ v }}</text>
      </template>
    </g>
    <line :x1="LABEL_W" :x2="W" :y1="y(limit)" :y2="y(limit)" stroke="#f87171" stroke-dasharray="5 4" stroke-width="1.2" />
    <text :x="W - 2" :y="y(limit) - 4" font-size="10" fill="#f87171" text-anchor="end">{{ t("limitLabel") }} {{ Math.round(limit) }}°</text>
    <polygon v-if="area" :points="area" fill="url(#hist-fill)" />
    <polyline v-if="points.length > 1" :points="line" fill="none" stroke="#34d399" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
    <circle v-if="points.length" :cx="x(points.length - 1)" :cy="y(points[points.length - 1])" r="3.5" fill="#34d399" />
    <g font-size="10" fill="#71717a">
      <text :x="LABEL_W" :y="TOP + H + 14">{{ t("historyRange") }}</text>
      <text :x="W" :y="TOP + H + 14" text-anchor="end">{{ t("now") }}</text>
    </g>
  </svg>
</template>
