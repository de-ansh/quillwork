export default function Logo({ className = "h-8 w-8" }: { className?: string }) {
    return (
        <img src={import.meta.env.BASE_URL + "logo.svg"} alt="" aria-hidden="true" className={className} />
    )
}
