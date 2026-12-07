import { useState, type ComponentProps, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"

/** A button that asks first: for actions you can't take back, like posting to LinkedIn or skipping a slot. */
export default function ConfirmButton({ title, description, confirmLabel, confirmVariant, onConfirm, children, ...button }: {
    title: string; description: ReactNode; confirmLabel: string; confirmVariant?: "default" | "destructive"; onConfirm: () => void; children: ReactNode
} & ComponentProps<typeof Button>) {
    const [open, setOpen] = useState(false)
    return (
        <>
            <Button type="button" {...button} onClick={() => setOpen(true)}>{children}</Button>
            <Dialog open={open} onOpenChange={setOpen}>
                <DialogContent>
                    <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription>{description}</DialogDescription></DialogHeader>
                    <DialogFooter>
                        <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
                        <Button variant={confirmVariant ?? (button.variant === "destructive" ? "destructive" : "default")} onClick={() => { setOpen(false); onConfirm() }}>{confirmLabel}</Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </>
    )
}
