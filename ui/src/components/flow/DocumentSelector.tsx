"use client";

import { FileText } from "lucide-react";
import Link from "next/link";

import type { DocumentResponseSchema } from "@/client/types.gen";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

interface DocumentSelectorProps {
    value: string[];
    onChange: (uuids: string[]) => void;
    documents: DocumentResponseSchema[];
    disabled?: boolean;
    label?: string;
    description?: string;
    showLabel?: boolean;
}

export function DocumentSelector({
    value,
    onChange,
    documents,
    disabled = false,
    label = "Knowledge Base Files",
    description = "Select uploaded files this node can search during the call.",
    showLabel = true,
}: DocumentSelectorProps) {
    const readyDocs = documents.filter((d) => d.processing_status === "completed");
    const pendingCount = documents.filter(
        (d) => d.processing_status === "pending" || d.processing_status === "processing",
    ).length;

    const handleToggle = (docUuid: string, checked: boolean) => {
        if (checked) {
            onChange(Array.from(new Set([...value, docUuid])));
        } else {
            onChange(value.filter((id) => id !== docUuid));
        }
    };

    return (
        <div className="grid gap-2">
            {showLabel && (
                <>
                    <Label>{label}</Label>
                    {description && (
                        <Label className="text-xs text-muted-foreground">
                            {description}
                        </Label>
                    )}
                </>
            )}

            {readyDocs.length === 0 ? (
                <div className="rounded-md border border-dashed p-3 text-xs text-muted-foreground">
                    {pendingCount > 0
                        ? `${pendingCount} file(s) are still indexing...`
                        : "No ready files found. "}
                    <Link href="/files" className="underline text-primary ml-1">
                        Upload files
                    </Link>
                </div>
            ) : (
                <div className="space-y-2 max-h-48 overflow-y-auto border rounded-md p-2.5 bg-background">
                    {readyDocs.map((doc) => {
                        const checked = value.includes(doc.document_uuid);
                        const checkboxId = `kb-doc-${doc.document_uuid}`;
                        return (
                            <div
                                key={doc.document_uuid}
                                className="flex items-center space-x-2.5 py-1"
                            >
                                <Checkbox
                                    id={checkboxId}
                                    checked={checked}
                                    disabled={disabled}
                                    onCheckedChange={(next) =>
                                        handleToggle(doc.document_uuid, Boolean(next))
                                    }
                                />
                                <Label
                                    htmlFor={checkboxId}
                                    className="flex items-center gap-2 text-sm font-normal cursor-pointer flex-1 min-w-0"
                                >
                                    <FileText className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
                                    <span className="truncate">{doc.filename}</span>
                                    <span className="text-xs text-muted-foreground shrink-0">
                                        ({doc.retrieval_mode === "full_document"
                                            ? "full doc"
                                            : `${doc.total_chunks} chunks`})
                                    </span>
                                </Label>
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}
