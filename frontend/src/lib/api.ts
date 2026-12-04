import axios, { AxiosError } from "axios"

/** Same origin as the page (Vite proxies /api in development), so the session cookie and the CSRF Origin check just work. */
export const api = axios.create({ baseURL: "/api/v1", withCredentials: true })

/** The message to show for a failed request: the API's own `detail` when it sent one. */
export function errorMessage(e: unknown): string {
    if (e instanceof AxiosError) {
        const detail = e.response?.data?.detail
        if (typeof detail === "string") return detail
        if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg
        if (!e.response) return "Can't reach Quillwork. Check your connection and try again."
    }
    return "Something went wrong. Try again."
}

export type Me = {
    id: number
    email: string | null
    name: string
    timezone: string
    has_gemini_key: boolean
    gemini_key_hint: string | null
    linkedin_connected: boolean
    linkedin_name: string | null
    linkedin_expires_at: string | null
    google_connected: boolean
    email_alerts: boolean
    email_alerts_available: boolean
    slack_connected: boolean
    slack_user_id: string | null
    slack_token_hint: string | null
    slack_secret_hint: string | null
    slack_actions_url: string | null
    slack_events_url: string | null
}

export type Profile = {
    about: string
    voice: string
    audience: string
    formatting: string
    hashtags: string
    avoid: string
    topics: string[]
    days: string[]
    times: string[]
    draft_hours_ahead: number
    auto_suggest_ideas: boolean
    link_in_comment: boolean
    model: string
    image_model: string
}

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const

/** Where sign-in starts: a full-page visit, since LinkedIn and Google take over the window. */
export const signInUrl = (provider: "linkedin" | "google", next = "/") =>
    `/api/v1/auth/${provider}/start?next=${encodeURIComponent(next)}`

export type PostStatus = "draft" | "approved" | "published" | "failed" | "skipped" | "missed"
export type Post = {
    id: number
    slot: string | null
    status: PostStatus
    idea: string | null
    topic: string | null
    text: string | null
    x_text: string | null
    has_image: boolean
    image_url: string | null
    error: string | null
    linkedin_url: string | null
    published_at: string | null
}
export type PostAction = "approve" | "save" | "skip" | "regenerate" | "post_now" | "x" | "save_x" | "image" | "image_remove" | "reschedule"
export type Idea = { id: number; text: string; created_at: string }
export type NextDraft = {
    ready: boolean
    blockers: string[]
    warnings: string[]
    next_slot: string | null
    draft_at: string | null
    source: "idea" | "auto_suggest" | "topic" | "none"
    preview: string | null
    queued_ideas: number
    auto_suggest_ideas: boolean
    draft_hours_ahead: number
}
export type CalendarEntry = { time: string; status: PostStatus | "open"; post_id: number | null; label: string; post: Post | null }
export type Calendar = { timezone: string; today: string; days: { date: string; entries: CalendarEntry[] }[] }

/** Same rule as the server: Approve and Post now refuse while a [placeholder] is left. */
export const PLACEHOLDER = /\[[^\]\n]{1,40}\]/

/** A slot in the user's own time zone, like "Tue 1 Dec, 10:30". */
export function formatSlot(iso: string | null, timeZone: string): string {
    if (!iso) return "Unscheduled"
    return new Intl.DateTimeFormat("en-GB", { timeZone, weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso))
}

/** Format an ISO instant as YYYY-MM-DDTHH:mm in the given time zone for datetime-local inputs. */
export function toLocalInputValue(iso: string | null, timeZone: string): string {
    if (!iso) return ""
    const parts = new Intl.DateTimeFormat("en-CA", {
        timeZone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
    }).formatToParts(new Date(iso))
    const get = (t: string) => parts.find((p) => p.type === t)?.value ?? ""
    return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`
}
