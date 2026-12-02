export default function Logo({ className = "h-8 w-8" }: { className?: string }) {
    return (
        <svg viewBox="0 0 512 512" aria-hidden="true" className={className}>
            <rect width="512" height="512" rx="112" fill="#1d2a4a" />
            <path d="M138 392C166 292 246 172 398 102C386 168 356 212 316 236L344 240C302 302 230 354 138 392Z" fill="#fff" />
            <path d="M138 392L338 170" stroke="#1d2a4a" strokeWidth="9" strokeLinecap="round" />
            <path d="M138 418Q250 440 380 410" fill="none" stroke="#f4b740" strokeWidth="16" strokeLinecap="round" />
        </svg>
    )
}
