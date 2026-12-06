export type Scorecard = {
  criteria: Record<string, { score: number; why: string }>;
  compliance?: { score: number; why: string };
  groups: Record<string, { label: string; rating: number; points: number; max: number }>;
  total: number | null;
  verdict: string;
  summary?: string;
  fix_first?: string;
  scored?: string;
};

export type Check = {
  name: string; slug: string; platform: string; checked: string;
  probe: { width: number; height: number; fps: number; duration: number; has_audio: boolean };
  loudness: { lufs: number | null; true_peak: number | null };
  cuts: number[]; shots: number[];
  transcript: { transcript: string; hook: string; cta: string; wpm: number | null } | null;
  results: { area: string; status: "pass" | "warn" | "fail"; detail: string }[];
  manual: string[];
  summary: { pass: number; warn: number; fail: number };
  scorecard?: Scorecard | null;
};

export type Item = {
  key: string;
  platform: "youtube" | "instagram" | "tiktok" | string;
  id: string;
  url: string;
  title: string;
  channel: string;
  channel_url: string;
  followers: number | null;
  views: number | null;
  likes: number | null;
  comments: number | null;
  published: string | null;
  per_day: number | null;
  rise_per_day: number | null;
  outlier: number | null;
  label?: string;
  weighted?: number;
  thumbnail?: string;
  duration?: number | null;
  early?: boolean;
  engagement: number | null;
  found_by: string[];
  hook?: string;
  cta?: string;
  wpm?: number | null;
  creator_pct?: number | null;
  vs_pace?: number | null;
  vs_topic?: number | null;
  emerging?: boolean;
  own?: boolean;
  questions?: string[];
  scorecard?: Scorecard;
  shares?: number | null;
  saves?: number | null;
  top_comments?: { text: string; likes: number | null }[];
  transcript?: string;
  breakdown?: Breakdown | null;   // Gemini watched the video (python -m viral_scout breakdown)
  description?: string;
  new: boolean;
  tracked: boolean;
  watched: boolean;
  saved: boolean;
  dismissed: boolean;
  first_seen?: string | null;   // first time viral-scout saw it; history holds every scan
  history: [string, number | null][];
};

export type SwipeNote = {
  file: string;
  kind?: string;            // "ad" for a saved competitor ad (post_id is then the ad key); videos have none
  days_running?: number | string;
  variants?: number | string;
  ad_score?: number | string;
  title?: string;
  status?: string;
  format?: string;
  platform?: string;
  url?: string;
  post_id?: string;
  creator?: string;
  views?: number;
  likes?: number;
  outlier?: number;
  hook?: string;
  thumbnail?: string;
  saved?: string;
  body: string;
};

export type Profile = {
  name: string;
  business: string;
  date: string;
  items: Item[];
  sections: { by_day: string[]; outliers: string[]; rising: string[]; seeds: string[]; own?: string[] };
  suggested_hashtags: string[];
  repeat_creators: string[];
  skipped: string[];
  errors: string[];
  ideas: { date: string; file: string; markdown: string }[];
  reports: string[];
  swipe: SwipeNote[];
  runs: { ts: string; items?: number; errors?: number; usage?: Record<string, number> }[];
  usage?: Record<string, number>;
  checks?: Check[];
  budget?: string[];
  trends?: { hashtag: string; views: number | null; posts: number | null; rank: number; on_topic: boolean }[];
  sources: { keywords: number; hashtags: number; watch: number; seeds: number };
  ads_summary?: { date: string | null; ads: number; advertisers: number } | null;
  display_name?: string | null;
  setup?: Setup;
};

/** What each section of a business is configured with (counts from the profile), for the overview. */
export type Setup = {
  ads: { advertisers: number; keywords: number; domains: number; countries: string[] } | null;
  demand: { terms: number; geo: string | null } | null;
  local: boolean; perf: boolean; own: number; tiktok: number;
};

/** Editable profile fields from `python -m viral_scout profile <name> get` (raw YAML values). */
export type ProfileFields = { name: string; base: string; fields: Record<string, unknown>; kinds: Record<string, string> };

export type IndexEntry = {
  display_name?: string | null;
  demand?: boolean;
  name: string;
  date: string;
  business: string;
  posts: number;
  outliers: number;
  mega: number;
  new: number;
  saved: number;
  ideas: number;
  ads?: number | null;
  perf?: boolean;
  top: { title: string; thumbnail?: string; outlier: number | null; channel: string; url: string }[];
  /** One line per feature for the business card (viral_scout/export.py _features). Missing = not set up / not run. */
  features?: {
    ads?: { ads: number; running: number; long: number; advertisers: number; date?: string | null };
    demand?: { in_season: string[]; terms: number; next: { term: string; start_by: string } | null; date?: string | null };
    perf?: { records: number; date?: string | null };
    paid?: { cap: number; spent: number; projected: number; running: number };
  };
};

/** One ad from the ads scout (web/data/ads/<profile>.json). Scores are proxies, not spend or ROAS. */
export type AdItem = {
  key: string;
  source: "meta_api" | "tiktok_api" | "apify_meta" | "apify_tiktok_top" | "apify_google" | "apify_linkedin" | string;
  id: string;
  advertiser: string;
  advertiser_id?: string;
  url: string;
  image?: string;
  video?: string;
  body?: string;
  title?: string;
  link_caption?: string;
  link_url?: string;
  landing_domain?: string;
  cta_text?: string;
  format: string;
  platforms: string[];
  countries?: string[];
  start: string | null;
  stop: string | null;
  active: boolean;
  days_running: number | null;
  reach: number | null;
  reach_label?: string;
  likes?: number | null;
  variants: number;
  group?: string;
  hook: string;
  offers: string[];
  offer_text?: string[];
  cta: string;
  ad_score: number;
  labels: string[];
  found_by: string[];
  new?: boolean;
  first_seen?: string;   // first/last time viral-scout saw it (run history)
  last_seen?: string;
  transcript?: AdTranscript;  // video ads: local Whisper (ad <p> <key> transcribe)
  ai?: AdAI;                  // AI breakdown + our version (ad <p> <key> analyze)
  swipe_note?: string;        // path of the swipe note in the vault
};

export type AdTranscript = { text: string; segments: [number, string][]; duration: number; lang: string; date: string; words: number };
export type AdOurVersion = {
  angle: string; hook: string; primary_text: string; headline: string; cta: string; format: string; visual: string;
  why: string; must_be_true: string[];
};
export type AdAI = {
  summary: string; angle: string; audience: string;
  structure: { part: string; text: string; note: string }[];
  scorecard: Record<string, { score: number; why: string }>;
  risks: string[]; our_version: AdOurVersion; test_ideas: string[];
  total: number | null; date: string; cost_usd: number | null; model: string | null; had_image: boolean; had_transcript: boolean;
};

export type AdvertiserRow = {
  advertiser: string;
  ads: number;
  active: number;
  longest_days: number | null;
  long_runners: number;
  max_variants: number;
  formats: Record<string, number>;
  platforms: string[];
  offers: Record<string, number>;
  launched_last_14d: number;
  launch_burst: boolean;
  domains: string[];
  sources: string[];
  best_score: number;
};

export type AdsData = {
  profile: string;
  business?: string;
  date: string;
  countries?: string[];
  ads: AdItem[];
  advertisers: AdvertiserRow[];
  offers: { offer: string; ads: number; long_runners: number }[];
  coverage: string[];
  lookup: { label: string; kind: string; links: Record<string, string> }[];
  skipped: string[];
  errors: string[];
  usage?: Record<string, number>;
  budget?: string[];
  reports?: string[];
};

/** What Gemini saw in a video (viral_scout/breakdown.py). Every field may be missing. */
export type Breakdown = {
  concept?: string;
  format?: string;
  hook?: { visual?: string; on_screen_text?: string; audio?: string; why?: string };
  on_screen_text?: string[];
  beats?: { t?: string; what?: string }[];
  retention?: string[];
  editing?: { cuts_per_10s?: number; captions?: string; sound?: string; people?: string };
  reward?: { type?: string; what?: string };
  ending?: string;
  sound_off?: string;
  borrow?: string;
  model?: string;
  date?: string;
};
