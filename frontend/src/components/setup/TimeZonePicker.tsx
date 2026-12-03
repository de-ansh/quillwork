import { useEffect, useId, useMemo, useRef, useState } from "react"
import { Check, ChevronsUpDown, Search } from "lucide-react"
import { cn } from "@/lib/utils"

// Country words people search for that zone names don't contain
const ALIASES: Record<string, string> = {
    "Asia/Kolkata": "India IST", "Asia/Calcutta": "India IST", "Europe/London": "UK Britain",
    "America/New_York": "US Eastern", "America/Chicago": "US Central", "America/Denver": "US Mountain",
    "America/Los_Angeles": "US Pacific", "Asia/Dubai": "UAE", "Asia/Singapore": "Singapore SGT",
}

function utcOffset(zone: string): string {
    try {
        const part = new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "shortOffset" })
            .formatToParts(new Date()).find((p) => p.type === "timeZoneName")
        return part?.value.replace(/^GMT$/, "GMT+0") ?? ""
    } catch {
        return ""
    }
}

const label = (zone: string) => zone.replaceAll("_", " ").replaceAll("/", " / ")

/** A time zone picker you can type into: matches city, region, country (common ones) or offset like "+5:30". */
export default function TimeZonePicker({ id, value, zones, onChange }: { id: string; value: string; zones: string[]; onChange: (zone: string) => void }) {
    const [open, setOpen] = useState(false)
    const [query, setQuery] = useState("")
    const [active, setActive] = useState(0)
    const root = useRef<HTMLDivElement>(null)
    const list = useRef<HTMLUListElement>(null)
    const trigger = useRef<HTMLButtonElement>(null)
    const listId = useId()
    const all = useMemo(() => (zones.includes(value) ? zones : [value, ...zones]).map((zone) => ({ zone, offset: utcOffset(zone) })), [zones, value])
    const matches = useMemo(() => {
        const q = query.trim().toLowerCase()
        const words = q.split(/\s+/).filter(Boolean)
        const hits = all.filter(({ zone, offset }) => {
            const text = `${zone.replaceAll("_", " ")} ${offset} ${ALIASES[zone] ?? ""}`.toLowerCase()
            return words.every((w) => text.includes(w))
        })
        // A country or a city starting with what was typed beats a match inside a name ("india" -> India, not Indiana)
        const rank = (zone: string) => (ALIASES[zone]?.toLowerCase().split(" ").includes(q) ? 0
            : (zone.split("/").pop() ?? "").replaceAll("_", " ").toLowerCase().startsWith(q) ? 1 : 2)
        return q ? hits.map((h, i) => ({ h, i, r: rank(h.zone) })).sort((a, b) => a.r - b.r || a.i - b.i).map(({ h }) => h) : hits
    }, [all, query])
    const current = all.find((z) => z.zone === value)

    useEffect(() => {
        if (!open) return
        const away = (e: MouseEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false) }
        document.addEventListener("mousedown", away)
        return () => document.removeEventListener("mousedown", away)
    }, [open])
    useEffect(() => {
        if (open) list.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" })
    }, [active, open])

    const show = () => {
        setQuery("")
        setActive(Math.max(0, all.findIndex((z) => z.zone === value)))
        setOpen(true)
    }
    const choose = (zone: string) => {
        onChange(zone)
        setOpen(false)
        trigger.current?.focus()
    }
    const keys = (e: React.KeyboardEvent) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault()
            setActive((i) => Math.min(Math.max(i + (e.key === "ArrowDown" ? 1 : -1), 0), Math.max(matches.length - 1, 0)))
        } else if (e.key === "Enter") {
            e.preventDefault()
            if (matches[active]) choose(matches[active].zone)
        } else if (e.key === "Escape") {
            e.preventDefault()
            setOpen(false)
            trigger.current?.focus()
        }
    }

    return (
        <div ref={root} className="relative">
            <button ref={trigger} id={id} type="button" aria-haspopup="listbox" aria-expanded={open}
                onClick={() => (open ? setOpen(false) : show())}
                onKeyDown={(e) => { if (e.key === "ArrowDown" && !open) { e.preventDefault(); show() } }}
                className="flex h-10 w-full items-center justify-between gap-2 rounded-md border border-input bg-background px-3 text-left text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                <span className="truncate">{label(value)}</span>
                <span className="flex shrink-0 items-center gap-2 text-muted-foreground">
                    <span className="tabular-nums">{current?.offset}</span>
                    <ChevronsUpDown className="h-4 w-4" aria-hidden="true" />
                </span>
            </button>
            {open && (
                <div className="absolute z-50 mt-1 w-full overflow-hidden rounded-md border bg-popover text-popover-foreground shadow-md">
                    <div className="flex items-center gap-2 border-b px-3">
                        <Search className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                        <input autoFocus role="combobox" aria-label="Search time zones" aria-expanded="true" aria-controls={listId}
                            aria-activedescendant={matches[active] ? `${listId}-${active}` : undefined}
                            value={query} onChange={(e) => { setQuery(e.target.value); setActive(0) }} onKeyDown={keys}
                            placeholder="Search city, country or offset (e.g. India, +5:30)"
                            className="h-10 w-full bg-transparent text-sm outline-none placeholder:text-muted-foreground" />
                    </div>
                    <ul ref={list} id={listId} role="listbox" aria-label="Time zones" className="max-h-64 overflow-y-auto p-1">
                        {matches.map(({ zone, offset }, i) => (
                            <li key={zone} id={`${listId}-${i}`} data-index={i} role="option" aria-selected={zone === value}
                                onMouseEnter={() => setActive(i)} onMouseDown={(e) => e.preventDefault()} onClick={() => choose(zone)}
                                className={cn("flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm", i === active && "bg-accent text-accent-foreground")}>
                                <Check className={cn("h-4 w-4 shrink-0", zone === value ? "opacity-100" : "opacity-0")} aria-hidden="true" />
                                <span className="truncate">{label(zone)}</span>
                                <span className="ml-auto shrink-0 tabular-nums text-xs text-muted-foreground">{offset}</span>
                            </li>
                        ))}
                        {!matches.length && <li className="px-2 py-6 text-center text-sm text-muted-foreground">No time zone matches “{query}”</li>}
                    </ul>
                </div>
            )}
        </div>
    )
}
