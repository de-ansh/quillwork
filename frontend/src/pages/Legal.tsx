import type { ReactNode } from "react"
import { Link } from "react-router-dom"
import Logo from "@/components/Logo"

const UPDATED = "4 December 2026"
const CONTACT = "privacy@signalworklabs.dev"
const Mail = () => <a className="underline underline-offset-4" href={`mailto:${CONTACT}`}>{CONTACT}</a>

function LegalPage({ title, children }: { title: string; children: ReactNode }) {
    return (
        <main className="min-h-screen bg-background">
            <div className="mx-auto max-w-3xl px-5 py-10 sm:py-14">
                <Link to="/signin" className="mb-10 inline-flex items-center gap-2.5 text-sm font-semibold">
                    <Logo className="h-7 w-7" /> Quillwork
                </Link>
                <article className="space-y-5 text-[15px] leading-relaxed text-foreground/90 [&_h2]:pt-4 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-foreground [&_li]:ml-5 [&_li]:list-disc [&_li]:pl-1 [&_ul]:space-y-1.5">
                    <header className="space-y-1">
                        <h1 className="text-3xl font-semibold tracking-tight text-foreground">{title}</h1>
                        <p className="text-sm text-muted-foreground">Last updated {UPDATED}</p>
                    </header>
                    {children}
                </article>
                <nav className="mt-12 flex gap-5 border-t pt-5 text-sm text-muted-foreground">
                    <Link to="/privacy" className="hover:text-foreground">Privacy Policy</Link>
                    <Link to="/terms" className="hover:text-foreground">Terms of Service</Link>
                    <Link to="/signin" className="hover:text-foreground">Sign in</Link>
                </nav>
            </div>
        </main>
    )
}

export function Privacy() {
    return (
        <LegalPage title="Privacy Policy">
            <p>
                Quillwork (quill.signalworklabs.dev) drafts LinkedIn posts in your voice and publishes the ones you approve. It is run by
                Signalwork Labs. This page explains what Quillwork stores, why, who else handles it, and how to remove it. Questions: <Mail />.
            </p>

            <h2>What we store</h2>
            <ul>
                <li><b>Your account:</b> your name, your email address (only when LinkedIn or Google confirms it is verified), the IDs of your LinkedIn and Google accounts, and your time zone.</li>
                <li><b>Your connections:</b> your LinkedIn access token, your Google Gemini API key, and, if you connect Slack, your Slack bot token, signing secret and member ID. These are encrypted before they are stored, and Quillwork only ever shows you the last 4 characters of a key.</li>
                <li><b>Your content:</b> your profile (about you, voice, audience, format, topics), your posting schedule, your ideas, drafts and published posts, images Quillwork generates for them, the feedback you give when you rewrite a draft, and the LinkedIn ID of each published post.</li>
                <li><b>Cookies:</b> one cookie that keeps you signed in, and a short-lived one while you sign in. No analytics, advertising or tracking cookies, and no third-party scripts.</li>
                <li><b>Server logs:</b> technical details such as IP addresses may appear in server logs, used only for security and fixing problems.</li>
            </ul>
            <p>
                <b>Resumes</b> you upload to fill in your profile are read in memory and sent to Google Gemini with your key; the file is not saved.
                <b> Links</b> you put in an idea are fetched by our server so the draft can be based on the page; the page itself is not stored.
            </p>

            <h2>How we use it</h2>
            <p>
                Only to provide Quillwork: writing drafts, publishing the posts you approve at the time you chose, and telling you when something needs you.
                We don't sell your data, show ads, or use your content to train AI models.
            </p>

            <h2>Who else handles your data</h2>
            <ul>
                <li><b>Google Gemini:</b> your profile, ideas, drafts, the text of pages you link, and uploaded resumes are sent to Google to write drafts and images, using <i>your own</i> Gemini API key. Google's terms for that key apply. Depending on your Google plan, Google may use what it receives to improve its products; see Google's Gemini API terms.</li>
                <li><b>LinkedIn:</b> for signing in, and to publish the posts you approve (with their images, and a first comment with the link if you turn that on). Published posts are public on LinkedIn.</li>
                <li><b>Google sign-in:</b> if you use it, Google shares your name, email address and account ID with us.</li>
                <li><b>Resend:</b> sends our email alerts, so it receives your email address and the alert text.</li>
                <li><b>Slack:</b> only if you connect it: drafts and alerts are sent to your Slack.</li>
                <li><b>Oracle Cloud:</b> hosts Quillwork and its database, in Mumbai, India.</li>
                <li><b>Cloudflare:</b> runs the DNS for signalworklabs.dev.</li>
            </ul>

            <h2>How long we keep it, and deleting it</h2>
            <p>
                We keep your data while you have an account. <b>Settings › Account & security › Delete account</b> removes your account and everything above
                straight away. Database backups are made daily and kept for 14 days, so deleted data is gone from them within 14 days. Posts already published
                on LinkedIn stay there until you delete them on LinkedIn. You can disconnect Slack or remove your Gemini key in Settings at any time.
            </p>

            <h2>Your choices</h2>
            <p>
                You can see and change your information in Settings, turn off email alerts, delete your account, or email <Mail /> to ask for a copy of
                your data or for help with any of this. We reply within 30 days.
            </p>

            <h2>Security</h2>
            <p>Quillwork is served only over HTTPS, encrypts the tokens and keys it stores, and limits access to its servers. No system is perfectly secure; if we learn of a breach affecting your data we will tell you.</p>

            <h2>Children</h2>
            <p>Quillwork is not meant for anyone under 16.</p>

            <h2>Changes</h2>
            <p>If we change this policy we will update the date above, and tell you by email or in the app before a significant change takes effect.</p>
        </LegalPage>
    )
}

export function Terms() {
    return (
        <LegalPage title="Terms of Service">
            <p>
                These terms cover your use of Quillwork (quill.signalworklabs.dev), run by Signalwork Labs. By creating an account you agree to them.
                If you don't agree, please don't use Quillwork. Questions: <Mail />.
            </p>

            <h2>What Quillwork does</h2>
            <p>
                Quillwork uses AI to draft LinkedIn posts from your profile and ideas, and publishes the drafts you approve on your schedule.
                A draft is never published unless you approve it or press Post now.
            </p>

            <h2>Your account</h2>
            <p>You sign in with LinkedIn or Google. Keep access to those accounts secure: anyone who can sign in to them can use your Quillwork account.</p>

            <h2>Your content and responsibility</h2>
            <ul>
                <li>You own what you write and what Quillwork drafts for you, and you give us permission to store, process and publish it only to provide the service.</li>
                <li>AI drafts can be wrong, out of date or unsuitable. Read every draft before you approve it: you are responsible for what is posted from your account.</li>
                <li>Only post content you have the right to share, and follow LinkedIn's User Agreement and Professional Community Policies.</li>
            </ul>

            <h2>Your keys and other services</h2>
            <p>
                Quillwork uses your own Google Gemini API key, so Google bills you for that usage under your agreement with Google. Your use of LinkedIn,
                Google and Slack through Quillwork is also governed by their own terms.
            </p>

            <h2>Acceptable use</h2>
            <p>Don't use Quillwork to send spam, impersonate anyone, post unlawful, hateful or misleading content, break into or overload the service, or get around LinkedIn's limits.</p>

            <h2>Availability</h2>
            <p>
                We work to keep Quillwork running and posting on time, but it is provided "as is", without warranties. It can be unavailable, and a post can
                go out late or fail; you'll be told when a post fails. We may change features or stop offering Quillwork, and will give notice where we reasonably can.
            </p>

            <h2>Liability</h2>
            <p>To the extent the law allows, Signalwork Labs is not liable for indirect or consequential losses, or for content you approve and publish.</p>

            <h2>Ending your use</h2>
            <p>You can delete your account at any time in Settings. We may suspend or close accounts that break these terms.</p>

            <h2>Changes</h2>
            <p>If we change these terms we will update the date above and tell you before significant changes take effect. Continuing to use Quillwork after that means you accept them.</p>
        </LegalPage>
    )
}
