import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import PageHeader from "@/components/PageHeader"
import { PanelMessage, PanelSkeleton } from "@/components/Panel"
import StatusChip from "@/components/StatusChip"
import { api, DAYS, errorMessage, type Calendar as CalendarData } from "@/lib/api"
import { cn } from "@/lib/utils"

export default function Calendar() {
    const { data, isLoading, error } = useQuery({ queryKey: ["calendar"], queryFn: async () => (await api.get<CalendarData>("/calendar")).data })
    return (
        <div className="space-y-4">
            <PageHeader title="Calendar" description={data ? `This week and the next four, in ${data.timezone}.` : "This week and the next four."} />
            {isLoading ? <PanelSkeleton rows={6} /> : error ? <PanelMessage alert>{errorMessage(error)}</PanelMessage> : (
                <div className="grid grid-cols-1 gap-1.5 md:grid-cols-7">
                    {DAYS.map((d) => <div key={d} className="hidden text-center text-xs font-semibold text-muted-foreground md:block">{d}</div>)}
                    {data!.days.map(({ date, entries }) => {
                        const past = date < data!.today
                        return (
                            <div key={date} className={cn("min-h-[5.5rem] rounded-lg border bg-card p-2 text-xs", date === data!.today && "border-gold", past && "opacity-60", !entries.length && "hidden md:block")}>
                                <div className="mb-1 text-muted-foreground">{new Date(date + "T00:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })}</div>
                                {entries.map((e, i) => {
                                    const body = (
                                        <>
                                            <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5"><StatusChip status={e.status} /><b className="tabular-nums">{e.time}</b></div>
                                            <div className="mt-0.5 line-clamp-3 break-words">{e.label}</div>
                                        </>
                                    )
                                    return e.post_id
                                        ? <Link key={i} to={`/#post-${e.post_id}`} className="mt-1.5 block rounded p-1 hover:bg-accent">{body}</Link>
                                        : <div key={i} className="mt-1.5 p-1">{body}</div>
                                })}
                            </div>
                        )
                    })}
                </div>
            )}
        </div>
    )
}
