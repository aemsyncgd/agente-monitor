/// <reference types="@sveltejs/kit" />

declare global {
  namespace App {}

  interface ImportMetaEnv {
    readonly PUBLIC_DEMO_MODE?: string;
    readonly PUBLIC_API_BASE_URL?: string;
    readonly PUBLIC_DEMO_TIMEOUT_MS?: string;
    readonly PUBLIC_REFRESH_SECONDS?: string;
    readonly PUBLIC_TV_REFRESH_SECONDS?: string;
    readonly PUBLIC_OIDC_PROVIDER?: string;
    readonly PUBLIC_OIDC_ISSUER?: string;
    readonly PUBLIC_OIDC_CLIENT_ID?: string;
    readonly PUBLIC_OIDC_REDIRECT_URI?: string;
    readonly PUBLIC_OIDC_SCOPE?: string;
  }

  interface ImportMeta {
    readonly env: ImportMetaEnv;
  }
}

export {};
