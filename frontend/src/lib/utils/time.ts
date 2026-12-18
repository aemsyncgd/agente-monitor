/** Acepta marcas de tiempo en segundos (backend) o milisegundos (demo/legacy). */
export function seriesDate(time: number): Date {
  return new Date(Math.abs(time) > 1e12 ? time : time * 1000);
}
