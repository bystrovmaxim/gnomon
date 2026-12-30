// The standalone viewer's public prop types refer to its Vite build variables.
// Only its presentation is mounted here. Neither variable is read by the catalog.
interface ImportMetaEnv {
  readonly VITE_MAXITOR_API_BASE_URL?: string;
}
interface ImportMeta {
  readonly env: ImportMetaEnv;
}
declare const __MAXITOR_BUILD__: string;
