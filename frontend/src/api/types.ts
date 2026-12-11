// Types alignés sur les schémas Pydantic du backend (backend/src/recherches_immo/schemas).

export type Role = 'admin' | 'member'
export type AuthStage = 'totp_pending' | 'totp_enroll' | 'full'
export type PropertyType = 'maison' | 'terrain' | 'appartement' | 'immeuble' | 'autre'
export type SourceKind = 'email_alert' | 'scraper' | 'api'
export type EnergyClass = 'A' | 'B' | 'C' | 'D' | 'E' | 'F' | 'G'
export type Feature =
  | 'garage'
  | 'piscine'
  | 'plain_pied'
  | 'sous_sol'
  | 'assainissement_collectif'
  | 'jardin'
export type Heating = 'gaz' | 'electrique' | 'pompe_a_chaleur' | 'fioul' | 'bois'

export interface User {
  id: number
  email: string
  display_name: string
  role: Role
  is_active: boolean
  totp_enabled: boolean
  last_login_at: string | null
  created_at: string
}

export interface AuthState {
  stage: AuthStage
  user: User | null
  trusted_device_days?: number | null
}

export interface TrustedDevice {
  id: number
  label: string
  created_at: string
  last_used_at: string
  expires_at: string
  current: boolean
}

export interface SecuritySettings {
  trusted_device_days: number
}

export interface TotpSetup {
  secret: string
  otpauth_uri: string
  qr_svg: string
}

export interface Source {
  id: number
  code: string
  name: string
  kind: SourceKind
  connector: string
  website: string | null
  enabled: boolean
  interval_minutes: number
  config: Record<string, unknown>
  notes: string | null
  last_run_at: string | null
  last_success_at: string | null
  last_error: string | null
  consecutive_failures: number
  auto_disabled: boolean
}

export interface ConnectorInfo {
  key: string
  kind: SourceKind
  label: string
  description: string
  config_schema: {
    properties?: Record<string, { description?: string; default?: unknown; title?: string }>
    required?: string[]
  }
}

export interface Range {
  min: number | null
  max: number | null
}

export type Zone =
  | {
      kind: 'communes'
      insee_codes: string[]
      postal_codes: string[]
      labels: Record<string, string>
    }
  | { kind: 'radius'; label: string; lat: number; lon: number; radius_km: number }
  | { kind: 'departements'; codes: string[] }

export interface SearchCriteria {
  property_types: PropertyType[]
  zone: Zone
  price: Range
  living_area: Range
  rooms_min: number | null
  bedrooms_min: number | null
  land: { area: Range; buildable: boolean | null; serviced: boolean | null; plu_zones: string[] }
  energy: {
    dpe_max: EnergyClass | null
    ges_max: EnergyClass | null
    include_unknown: boolean
    exclude_works: boolean
    year_built_min: number | null
  }
  features_required: Feature[]
  heating: Heating[]
  keywords: { include: string[]; exclude: string[] }
  risks: { exclude_flood_zones: boolean; exclude_clay_shrink_high: boolean }
}

export interface NotifySettings {
  channels: ('email' | 'telegram')[]
  on_new: 'immediate' | 'digest' | 'off'
  price_drop_min_pct: number
}

export interface Search {
  id: number
  name: string
  owner_id: number | null
  active: boolean
  criteria: SearchCriteria
  check_interval_minutes: number
  source_ids: number[] | null
  notify: NotifySettings
  last_checked_at: string | null
  created_at: string
  updated_at: string
}

export type SearchInput = Pick<
  Search,
  'name' | 'active' | 'criteria' | 'check_interval_minutes' | 'source_ids' | 'notify'
>

export interface Listing {
  id: number
  source_id: number
  external_id: string
  url: string | null
  title: string | null
  property_type: PropertyType
  price: number | null
  living_area: number | null
  land_area: number | null
  rooms: number | null
  bedrooms: number | null
  city: string | null
  postal_code: string | null
  photos: string[]
  status: 'active' | 'removed'
  first_seen_at: string
  last_seen_at: string
  price_changed_at: string | null
}

export interface ListingPage {
  total: number
  items: Listing[]
}

export interface JobRun {
  id: number
  job: string
  source_id: number | null
  trigger: 'schedule' | 'manual'
  status: 'running' | 'success' | 'partial' | 'failed'
  started_at: string
  finished_at: string | null
  items_found: number
  items_new: number
  items_updated: number
  message: string | null
}

export interface SourceTestResult {
  ok: boolean
  items: number
  sample: Record<string, unknown>[]
  message: string | null
}

export interface Commune {
  insee: string
  name: string
  postal_codes: string[]
  departement: string | null
  lat: number | null
  lon: number | null
}

// --- Biens (lot 2a) ---------------------------------------------------------------------------

export type PropertyStatus =
  | 'nouveau'
  | 'a_consulter'
  | 'favori'
  | 'contacte'
  | 'visite'
  | 'offre'
  | 'ecarte'

export interface PropertySummary {
  id: number
  property_type: PropertyType
  title: string | null
  price: number | null
  previous_price: number | null
  price_changed_at: string | null
  living_area: number | null
  land_area: number | null
  rooms: number | null
  bedrooms: number | null
  city: string | null
  postal_code: string | null
  lat: number | null
  lon: number | null
  photo: string | null
  status: PropertyStatus
  is_active: boolean
  first_seen_at: string
  last_seen_at: string
  sources_count: number
  notes_count: number
  to_check: string[]
  offer: string | null
}

export interface PropertyPage {
  total: number
  items: PropertySummary[]
  counts: Partial<Record<PropertyStatus, number>>
}

export interface MapPoint {
  id: number
  lat: number
  lon: number
  price: number | null
  status: PropertyStatus
  property_type: PropertyType
  title: string | null
}

export interface PropertyNote {
  id: number
  user_id: number | null
  user_name: string | null
  body: string
  created_at: string
  updated_at: string
}

export interface PropertyDetail extends PropertySummary {
  description: string | null
  dpe: string | null
  ges: string | null
  insee_code: string | null
  photos: string[]
  attributes: {
    features?: Record<string, boolean>
    heating?: string[]
    buildable?: boolean
    serviced?: boolean
    works?: boolean
    year_built?: number
    offre?: string
  }
  status_changed_at: string | null
  status_changed_by: string | null
  listings: {
    id: number
    source_id: number
    source_name: string
    url: string | null
    title: string | null
    price: number | null
    status: 'active' | 'removed'
    first_seen_at: string
    last_seen_at: string
    price_changed_at: string | null
  }[]
  price_history: { price: number; observed_at: string }[]
  status_history: { status: PropertyStatus; user_name: string | null; changed_at: string }[]
  notes: PropertyNote[]
  matches: { search_id: number; search_name: string; to_check: string[]; first_matched_at: string }[]
}
