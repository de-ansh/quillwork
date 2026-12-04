import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { api, type Idea, type Me, type NextDraft, type Post, type PostAction, type Profile } from "@/lib/api"

export function useMe() {
    return useQuery({
        queryKey: ["me"],
        // 401 means signed out: return null instead of failing, so pages can redirect to sign-in.
        queryFn: async () => {
            try {
                return (await api.get<Me>("/account")).data
            } catch (e) {
                if (e instanceof AxiosError && e.response?.status === 401) return null
                throw e
            }
        },
        retry: false,
    })
}

export function useProfile(enabled = true) {
    return useQuery({ queryKey: ["profile"], queryFn: async () => (await api.get<Profile>("/profile")).data, enabled })
}

export function useSaveProfile() {
    const qc = useQueryClient()
    return useMutation({
        mutationFn: async (p: Profile) => (await api.put<Profile>("/profile", p)).data,
        onSuccess: (p) => {
            qc.setQueryData(["profile"], p)
            qc.invalidateQueries({ queryKey: ["ideas", "next"] })
            qc.invalidateQueries({ queryKey: ["calendar"] })
        },
    })
}

export function useUpdateAccount() {
    const qc = useQueryClient()
    return useMutation({
        mutationFn: async (body: { timezone?: string; name?: string; email_alerts?: boolean }) => (await api.patch<Me>("/account", body)).data,
        onSuccess: (me) => {
            qc.setQueryData(["me"], me)
            qc.invalidateQueries({ queryKey: ["ideas", "next"] })
            qc.invalidateQueries({ queryKey: ["calendar"] })
        },
    })
}

/** Everything a user must set before Quillwork can draft and post for them. */
export function missingSetup(me: Me, p: Profile | undefined) {
    return {
        linkedin: !me.linkedin_connected,
        gemini: !me.has_gemini_key,
        profile: !p || p.topics.length === 0 || !p.about.trim(),
        schedule: !p || p.days.length === 0 || p.times.length === 0,
    }
}

export function usePosts(view: "todo" | "history") {
    return useQuery({ queryKey: ["posts", view], queryFn: async () => (await api.get<Post[]>("/posts", { params: { view } })).data })
}

/** One action on a post. Refreshes both lists and the calendar, since an action can move a post between them. */
export function usePostAction(id: number) {
    const qc = useQueryClient()
    return useMutation({
        mutationFn: async ({
            action,
            ...body
        }: {
            action: PostAction
            text?: string
            feedback?: string
            x_text?: string
            slot?: string
            local_slot?: string
        }) => (await api.post<{ message: string; post: Post }>(`/posts/${id}/${action}`, body)).data,
        onSettled: () => {
            qc.invalidateQueries({ queryKey: ["posts"] })
            qc.invalidateQueries({ queryKey: ["calendar"] })
            qc.invalidateQueries({ queryKey: ["ideas", "next"] })
        },
    })
}

export function useIdeas() {
    return useQuery({ queryKey: ["ideas"], queryFn: async () => (await api.get<Idea[]>("/ideas")).data })
}

export function useNextDraft() {
    return useQuery({ queryKey: ["ideas", "next"], queryFn: async () => (await api.get<NextDraft>("/ideas/next")).data })
}
