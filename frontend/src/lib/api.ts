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
    model: string
    image_model: string
}

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const

/** Where sign-in starts: a full-page visit, since LinkedIn and Google take over the window. */
export const signInUrl = (provider: "linkedin" | "google", next = "/") =>
    `/api/v1/auth/${provider}/start?next=${encodeURIComponent(next)}`
