"use client";

import { FileText, Loader2, Upload, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import {
    getDocumentUploadUrlApiV1KnowledgeBaseDocumentsUploadUrlPost,
    processUploadedDocumentApiV1KnowledgeBaseDocumentsProcessPost,
} from "@/client";
import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
} from "@/components/ui/select";

interface DocumentUploadDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onUploadComplete?: () => void;
}

const MAX_FILE_SIZE = 25 * 1024 * 1024; // 25 MB
const ALLOWED_EXTENSIONS = [".pdf", ".txt", ".md", ".csv", ".docx", ".json"];

function formatBytes(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function hasAllowedExtension(filename: string): boolean {
    const lower = filename.toLowerCase();
    return ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export const DocumentUploadDialog = ({
    open,
    onOpenChange,
    onUploadComplete,
}: DocumentUploadDialogProps) => {
    const [files, setFiles] = useState<File[]>([]);
    const [retrievalMode, setRetrievalMode] = useState<"chunked" | "full_document">("chunked");
    const [uploading, setUploading] = useState(false);
    const [isDragging, setIsDragging] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const fileInputRef = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (open) {
            setFiles([]);
            setRetrievalMode("chunked");
            setError(null);
            setIsDragging(false);
        }
    }, [open]);

    const addFiles = useCallback((incoming: File[]) => {
        const valid: File[] = [];
        const errors: string[] = [];

        for (const file of incoming) {
            if (!hasAllowedExtension(file.name)) {
                errors.push(`${file.name}: unsupported type (allowed: ${ALLOWED_EXTENSIONS.join(", ")})`);
                continue;
            }
            if (file.size <= 0) {
                errors.push(`${file.name}: file is empty`);
                continue;
            }
            if (file.size > MAX_FILE_SIZE) {
                errors.push(`${file.name}: exceeds 25MB limit`);
                continue;
            }
            valid.push(file);
        }

        if (errors.length > 0) {
            setError(errors.join(" | "));
        } else {
            setError(null);
        }

        if (valid.length > 0) {
            setFiles((prev) => {
                const seen = new Set(prev.map((f) => `${f.name}:${f.size}`));
                const deduped = valid.filter((f) => !seen.has(`${f.name}:${f.size}`));
                return [...prev, ...deduped];
            });
        }
    }, []);

    const removeFile = (index: number) => {
        setFiles((prev) => prev.filter((_, idx) => idx !== index));
    };

    const handleUpload = async () => {
        if (files.length === 0) return;

        setUploading(true);
        setError(null);

        try {
            for (const file of files) {
                const mimeType = file.type || "application/octet-stream";
                const urlRes = await getDocumentUploadUrlApiV1KnowledgeBaseDocumentsUploadUrlPost({
                    body: {
                        filename: file.name,
                        mime_type: mimeType,
                        file_size: file.size,
                    },
                });

                if (urlRes.error || !urlRes.data) {
                    const errDetail = (urlRes.error as { detail?: string } | undefined)?.detail;
                    throw new Error(errDetail || `Failed to prepare upload for ${file.name}`);
                }

                const { upload_url, document_uuid, storage_key } = urlRes.data;

                const putRes = await fetch(upload_url, {
                    method: "PUT",
                    body: file,
                    headers: { "Content-Type": mimeType },
                });
                if (!putRes.ok) {
                    throw new Error(`Upload failed for ${file.name} (${putRes.status})`);
                }

                const procRes = await processUploadedDocumentApiV1KnowledgeBaseDocumentsProcessPost({
                    body: {
                        document_uuid,
                        storage_key,
                        filename: file.name,
                        file_size_bytes: file.size,
                        mime_type: mimeType,
                        retrieval_mode: retrievalMode,
                    },
                });
                if (procRes.error) {
                    const errDetail = (procRes.error as { detail?: string } | undefined)?.detail;
                    throw new Error(errDetail || `Failed to index ${file.name}`);
                }
            }

            setFiles([]);
            onUploadComplete?.();
            onOpenChange(false);
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to upload files");
        } finally {
            setUploading(false);
        }
    };

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle>Upload Knowledge Base Files</DialogTitle>
                    <DialogDescription>
                        Upload PDF, DOCX, TXT, MD, CSV, or JSON files (max 25MB each) so your voice agents can search them during calls.
                    </DialogDescription>
                </DialogHeader>

                {error && (
                    <div className="text-sm text-destructive bg-destructive/10 rounded-md p-2.5">
                        {error}
                    </div>
                )}

                <div className="space-y-4">
                    <div>
                        <input
                            ref={fileInputRef}
                            type="file"
                            accept={ALLOWED_EXTENSIONS.join(",")}
                            multiple
                            onChange={(e) => {
                                if (e.target.files) {
                                    addFiles(Array.from(e.target.files));
                                }
                                if (fileInputRef.current) fileInputRef.current.value = "";
                            }}
                            className="hidden"
                        />
                        <div
                            onDragOver={(e) => {
                                e.preventDefault();
                                setIsDragging(true);
                            }}
                            onDragLeave={() => setIsDragging(false)}
                            onDrop={(e) => {
                                e.preventDefault();
                                setIsDragging(false);
                                if (e.dataTransfer.files) {
                                    addFiles(Array.from(e.dataTransfer.files));
                                }
                            }}
                            className={`border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
                                isDragging ? "border-primary bg-primary/5" : "border-border"
                            }`}
                        >
                            <Upload className="w-8 h-8 mx-auto mb-2 text-muted-foreground" />
                            <p className="text-sm text-muted-foreground mb-3">
                                Drag &amp; drop files here, or choose from your computer
                            </p>
                            <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={uploading}
                                onClick={() => fileInputRef.current?.click()}
                            >
                                Select Files
                            </Button>
                        </div>
                    </div>

                    <div className="space-y-1.5">
                        <Label htmlFor="kb-retrieval-mode">Retrieval Mode</Label>
                        <Select
                            value={retrievalMode}
                            onValueChange={(v) => setRetrievalMode(v as "chunked" | "full_document")}
                            disabled={uploading}
                        >
                            <SelectTrigger id="kb-retrieval-mode">
                                <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem value="chunked">
                                    Chunked Search (recommended for manuals, FAQs, policies)
                                </SelectItem>
                                <SelectItem value="full_document">
                                    Full Document (return full document text on search)
                                </SelectItem>
                            </SelectContent>
                        </Select>
                    </div>

                    {files.length > 0 && (
                        <div className="space-y-2">
                            <Label className="text-xs text-muted-foreground">
                                Selected Files ({files.length})
                            </Label>
                            <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                                {files.map((file, idx) => (
                                    <div
                                        key={`${file.name}-${file.size}-${idx}`}
                                        className="flex items-center justify-between p-2.5 border rounded-md bg-muted/30"
                                    >
                                        <div className="flex items-center gap-2 min-w-0">
                                            <FileText className="w-4 h-4 text-primary shrink-0" />
                                            <span className="text-sm truncate">{file.name}</span>
                                            <span className="text-xs text-muted-foreground shrink-0">
                                                ({formatBytes(file.size)})
                                            </span>
                                        </div>
                                        <Button
                                            type="button"
                                            variant="ghost"
                                            size="icon"
                                            className="h-7 w-7 shrink-0"
                                            disabled={uploading}
                                            onClick={() => removeFile(idx)}
                                        >
                                            <X className="w-3.5 h-3.5" />
                                        </Button>
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}

                    <div className="flex justify-end gap-2 pt-2">
                        <Button
                            type="button"
                            variant="outline"
                            onClick={() => onOpenChange(false)}
                            disabled={uploading}
                        >
                            Cancel
                        </Button>
                        <Button
                            type="button"
                            onClick={handleUpload}
                            disabled={uploading || files.length === 0}
                        >
                            {uploading ? (
                                <>
                                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                                    Uploading &amp; Indexing...
                                </>
                            ) : (
                                `Upload ${files.length > 0 ? `(${files.length})` : ""}`
                            )}
                        </Button>
                    </div>
                </div>
            </DialogContent>
        </Dialog>
    );
};
