import { Route, Routes } from "react-router-dom"
import AppLayout from "@/layouts/AppLayout"
import Calendar from "@/pages/Calendar"
import Ideas from "@/pages/Ideas"
import Posts from "@/pages/Posts"
import Settings from "@/pages/Settings"
import { Privacy, Terms } from "@/pages/Legal"
import SignIn from "@/pages/SignIn"
import Welcome from "@/pages/Welcome"
import { useMe } from "@/lib/queries"
import { Navigate } from "react-router-dom"

function RequireSignIn({ children }: { children: React.ReactNode }) {
    const { data: me, isLoading } = useMe()
    if (isLoading) return null
    return me ? <>{children}</> : <Navigate to="/signin?next=/welcome" replace />
}

export default function App() {
    return (
        <Routes>
            <Route path="/signin" element={<SignIn />} />
            <Route path="/privacy" element={<Privacy />} />
            <Route path="/terms" element={<Terms />} />
            <Route path="/welcome" element={<RequireSignIn><Welcome /></RequireSignIn>} />
            <Route element={<AppLayout />}>
                <Route path="/" element={<Posts />} />
                <Route path="/ideas" element={<Ideas />} />
                <Route path="/calendar" element={<Calendar />} />
                <Route path="/settings" element={<Settings />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
    )
}
