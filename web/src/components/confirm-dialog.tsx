"use client";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";

export function ConfirmDialog({
  open,
  title,
  body,
  action,
  onConfirm,
  onClose,
}: {
  open: boolean;
  title: string;
  body: string;
  action: string;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-sm gap-4 p-6">
        <DialogTitle className="text-title-lg pr-10">{title}</DialogTitle>
        <DialogDescription className="text-body-sm text-instruction">{body}</DialogDescription>
        <div className="flex gap-2">
          <Button variant="outline" className="flex-1" onClick={onClose}>
            Keep it
          </Button>
          <Button variant="destructive" className="flex-1" onClick={onConfirm}>
            {action}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
