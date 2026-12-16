/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_SUPABASE_URL?: string;
  readonly VITE_SUPABASE_PUBLISHABLE_KEY?: string;
  readonly VITE_DISCOVERY_API_URL?: string;
  readonly VITE_ACCOUNT_API_URL?: string;
  readonly VITE_SOCIAL_API_URL?: string;
  readonly VITE_MESSAGING_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
