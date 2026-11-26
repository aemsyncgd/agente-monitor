<script lang="ts">
  import type { IconName } from '$lib/config/navigation';

  export let name: IconName = 'grid';
  export let size = 18;

  const paths: Record<IconName, string[]> = {
    grid: ['M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z'],
    server: ['M4 4h16v6H4zM4 14h16v6H4z', 'M8 7h.01M8 17h.01'],
    router: ['M4 4h16v8H4zM6 16h12v4H6z', 'M8 8h.01M12 18h.01'],
    olt: ['M3 5h18v10H3zM7 19h10', 'M7 9h4M7 12h8'],
    devices: ['M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z', 'M9 7h6v4H9zM10 17h4'],
    network: ['M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z', 'M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18'],
    clients: ['M4 20V8l8-4 8 4v12', 'M9 20v-6h6v6M8 10h.01M16 10h.01'],
    logs: ['M5 4h14v16H5z', 'M9 8h6M9 12h6M9 16h3'],
    settings: ['M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z', 'M19 12a7 7 0 0 0-.1-1l2-1.5-2-3.4-2.4 1a7 7 0 0 0-1.7-1L14.5 3h-4l-.3 2.1a7 7 0 0 0-1.7 1l-2.4-1-2 3.4 2 1.5a7 7 0 0 0 0 2l-2 1.5 2 3.4 2.4-1a7 7 0 0 0 1.7 1l.3 2.1h4l.3-2.1a7 7 0 0 0 1.7-1l2.4 1 2-3.4-2-1.5c.1-.3.1-.7.1-1z'],
    shield: ['M12 3l8 3v6c0 5-3.4 8.3-8 9-4.6-.7-8-4-8-9V6z', 'M9 12l2 2 4-4'],
    tv: ['M3 6h18v12H3zM8 21h8M12 18v3']
  };
</script>

<svg
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill="none"
  stroke="currentColor"
  stroke-width="1.7"
  stroke-linecap="round"
  stroke-linejoin="round"
  aria-hidden="true"
>
  {#each paths[name] as path}
    <path d={path} />
  {/each}
</svg>
