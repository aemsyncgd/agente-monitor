<script lang="ts">
  /** Sparkline SVG: coste casi nulo, ideal para tarjetas con muchas métricas. */
  export let values: number[] = [];
  export let color = '#60a5fa';
  export let height = 36;

  $: min = values.length ? Math.min(...values) : 0;
  $: max = values.length ? Math.max(...values) : 1;
  $: span = max - min || 1;
  $: points = values
    .map((value, index) => {
      const x = values.length > 1 ? (index / (values.length - 1)) * 100 : 0;
      const y = height - 2 - ((value - min) / span) * (height - 4);
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(' ');
</script>

<svg
  viewBox="0 0 100 {height}"
  preserveAspectRatio="none"
  style="height: {height}px"
  class="w-full"
  aria-hidden="true"
>
  <polyline points={points} fill="none" stroke={color} stroke-width="1.5" vector-effect="non-scaling-stroke" />
</svg>
