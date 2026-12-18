/** Valores que puede tener un campo de la ficha de cliente. */
type ClientStatusValue = string | number | boolean | null | undefined;

/**
 * Estado que debe verse en "Estado del servicio": el operacional de la ONU
 * publicado por la API (`estado_olt`) antes que el administrativo de WISP.
 */
export function clientServiceStatus(
  ficha: Record<string, ClientStatusValue> | null | undefined
): ClientStatusValue {
  return ficha?.estado_olt ?? ficha?.estado_servicio;
}
