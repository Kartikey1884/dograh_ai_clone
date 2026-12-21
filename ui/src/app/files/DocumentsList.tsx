"use client";

import {
    Download,
    Eye,
    FileText,
    Loader2,
    RefreshCw,
    RotateCw,
    Search,
    Trash2,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import {
    deleteDocumentApiV1KnowledgeBaseDocumentsDocumentUuidDelete,
    downloadDocumentApiV1KnowledgeBaseDocumentsDocumentUuidDownloadGet,
    getDocumentApiV1KnowledgeBaseDocumentsDocumentUuidGet,
    listDocumentsApiV1KnowledgeBaseDocumentsGet,
    reprocessDocumentApiV1KnowledgeBaseDocumentsDocumentUuidReprocessPost,
    searchDocumentsApiV1KnowledgeBaseDocumentsSearchPost,
} from "@/client/sdk.gen";
import type {
    DocumentDetailResponseSchema,
    DocumentResponseSchema,
    DocumentSearchChunkResultSchema,
} from "@/client/types.gen";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import logger from "@/lib/logger";

function formatBytes(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function StatusBadge({ status }: { status: string }) {
    switch (status) {
        case "completed":
            return <Badge variant="secondary">Ready</Badge>;
        case "processing":
        case "pending":
            return (
                <Badge variant="outline" className="gap-1">
                    <Loader2 className="h-3 w-3 animate-spin" />
                    {status === "pending" ? "Queued" : "Indexing"}
                </Badge>
            );
        case "failed":
            return <Badge variant="destructive">Failed</Badge>;
        default:
            return <Badge variant="outline">{status}</Badge>;
    }
}

export default function DocumentsList({ refreshKey }: { refreshKey?: number }) {
    const [documents, setDocuments] = useState<DocumentResponseSchema[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [searchQuery, setSearchQuery] = useState("");
    const [error, setError] = useState<string | null>(null);

    // Chunks preview dialog
    const [previewDoc, setPreviewDoc] = useState<DocumentDetailResponseSchema | null>(null);
    const [previewLoading, setPreviewLoading] = useState(false);

    // Test retrieval search
    const [kbQuery, setKbQuery] = useState("");
    const [searchingKb, setSearchingKb] = useState(false);
    const [searchResults, setSearchResults] = useState<DocumentSearchChunkResultSchema[] | null>(null);
    const [searchModeUsed, setSearchModeUsed] = useState<string | null>(null);

    const fetchDocuments = useCallback(async (silent = false) => {
        try {
            if (!silent) setIsLoading(true);
            setError(null);

            const response = await listDocumentsApiV1KnowledgeBaseDocumentsGet({
                query: { limit: 200 },
            });
            if (response.error || !response.data) {
                throw new Error("Failed to fetch files");
            }
            setDocuments(response.data.documents);
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to fetch files");
            logger.error("Error fetching KB documents:", err);
        } finally {
            if (!silent) setIsLoading(false);
        }
    }, []);

    useEffect(() => {
        fetchDocuments();
    }, [fetchDocuments, refreshKey]);

    // Auto-poll while any document is still indexing
    useEffect(() => {
        const hasInFlight = documents.some(
            (d) => d.processing_status === "pending" || d.processing_status === "processing",
        );
        if (!hasInFlight) return;
        const timer = setInterval(() => {
            void fetchDocuments(true);
        }, 2500);
        return () => clearInterval(timer);
    }, [documents, fetchDocuments]);

    const handleDelete = async (doc: DocumentResponseSchema) => {
        if (!confirm(`Delete "${doc.filename}" and its indexed chunks?`)) return;

        try {
            const response = await deleteDocumentApiV1KnowledgeBaseDocumentsDocumentUuidDelete({
                path: { document_uuid: doc.document_uuid },
            });
            if (response.error) {
                throw new Error("Failed to delete file");
            }
            toast.success("File deleted");
            fetchDocuments();
        } catch (err) {
            toast.error(err instanceof Error ? err.message : "Failed to delete file");
        }
    };

    const handleDownload = async (doc: DocumentResponseSchema) => {
        try {
            const res = await downloadDocumentApiV1KnowledgeBaseDocumentsDocumentUuidDownloadGet({
                path: { document_uuid: doc.document_uuid },
            });
            if (res.error || !res.data?.download_url) {
                throw new Error("Failed to get download link");
            }
            window.open(res.data.download_url, "_blank", "noopener,noreferrer");
        } catch (err) {
            toast.error(err instanceof Error ? err.message : "Download failed");
        }
    };

    const handleReprocess = async (doc: DocumentResponseSchema) => {
        try {
            const res = await reprocessDocumentApiV1KnowledgeBaseDocumentsDocumentUuidReprocessPost({
                path: { document_uuid: doc.document_uuid },
            });
            if (res.error) {
                throw new Error("Failed to reprocess file");
            }
            toast.success(`Re-indexing "${doc.filename}"`);
            fetchDocuments(true);
        } catch (err) {
            toast.error(err instanceof Error ? err.message : "Failed to re-index file");
        }
    };

    const handlePreview = async (doc: DocumentResponseSchema) => {
        setPreviewLoading(true);
        try {
            const res = await getDocumentApiV1KnowledgeBaseDocumentsDocumentUuidGet({
                path: { document_uuid: doc.document_uuid },
            });
            if (res.error || !res.data) {
                throw new Error("Failed to load chunk preview");
            }
            setPreviewDoc(res.data);
        } catch (err) {
            toast.error(err instanceof Error ? err.message : "Failed to preview file");
        } finally {
            setPreviewLoading(false);
        }
    };

    const handleTestSearch = async (e: React.FormEvent) => {
        e.preventDefault();
        const q = kbQuery.trim();
        if (!q) return;
        setSearchingKb(true);
        try {
            const res = await searchDocumentsApiV1KnowledgeBaseDocumentsSearchPost({
                body: { query: q, top_k: 5 },
            });
            if (res.error || !res.data) {
                throw new Error("Search failed");
            }
            setSearchResults(res.data.results);
            setSearchModeUsed(res.data.mode_used);
        } catch (err) {
            toast.error(err instanceof Error ? err.message : "Search failed");
        } finally {
            setSearchingKb(false);
        }
    };

    const filteredDocuments = documents.filter((doc) => {
        if (!searchQuery) return true;
        const q = searchQuery.toLowerCase();
        return (
            doc.filename.toLowerCase().includes(q) ||
            doc.document_uuid.toLowerCase().includes(q) ||
            doc.processing_status.toLowerCase().includes(q)
        );
    });

    if (isLoading && documents.length === 0) {
        return (
            <div className="space-y-4">
                {[1, 2, 3].map((i) => (
                    <div key={i} className="flex items-center justify-between p-4 border rounded-lg">
                        <div className="space-y-2 flex-1">
                            <Skeleton className="h-4 w-48" />
                            <Skeleton className="h-3 w-64" />
                        </div>
                        <Skeleton className="h-8 w-24" />
                    </div>
                ))}
            </div>
        );
    }

    if (error) {
        return (
            <div className="p-4 bg-destructive/10 border border-destructive/20 rounded-lg text-destructive">
                {error}
            </div>
        );
    }

    return (
        <div className="space-y-6">
            {/* Search and Refresh */}
            <div className="flex items-center gap-4">
                <div className="relative flex-1">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                    <Input
                        placeholder="Filter files by name, UUID, or status..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        className="pl-10"
                    />
                </div>
                <Button
                    variant="outline"
                    size="icon"
                    onClick={() => fetchDocuments()}
                    disabled={isLoading}
                    title="Refresh"
                >
                    <RefreshCw className={`h-4 w-4 ${isLoading ? "animate-spin" : ""}`} />
                </Button>
            </div>

            <div className="text-sm text-muted-foreground">
                {filteredDocuments.length} file{filteredDocuments.length !== 1 ? "s" : ""}
                {searchQuery && ` matching "${searchQuery}"`}
            </div>

            {filteredDocuments.length === 0 ? (
                <div className="text-center py-12 border rounded-lg border-dashed">
                    <FileText className="w-12 h-12 text-muted-foreground mx-auto mb-4" />
                    <p className="text-muted-foreground">
                        {searchQuery ? "No files match your filter" : "No files uploaded yet"}
                    </p>
                </div>
            ) : (
                <div className="space-y-3">
                    {filteredDocuments.map((doc) => {
                        const indexingMode =
                            (doc.docling_metadata?.indexing_mode as string | undefined) ??
                            (doc.embedding_model ? "vector+fulltext" : "fulltext");
                        return (
                            <div
                                key={doc.document_uuid}
                                className="flex items-center justify-between p-4 border rounded-lg hover:bg-muted/50 transition-colors gap-4"
                            >
                                <div className="flex items-start gap-3 flex-1 min-w-0">
                                    <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center shrink-0">
                                        <FileText className="w-5 h-5 text-primary" />
                                    </div>
                                    <div className="flex-1 min-w-0 space-y-1">
                                        <div className="flex items-center gap-2 flex-wrap">
                                            <span className="font-medium truncate max-w-[360px]">
                                                {doc.filename}
                                            </span>
                                            <StatusBadge status={doc.processing_status} />
                                            <Badge variant="outline" className="text-xs">
                                                {doc.retrieval_mode === "full_document"
                                                    ? "Full Document"
                                                    : `${doc.total_chunks} chunk${doc.total_chunks !== 1 ? "s" : ""}`}
                                            </Badge>
                                        </div>
                                        <div className="flex items-center gap-3 text-xs text-muted-foreground flex-wrap">
                                            <span>{formatBytes(doc.file_size_bytes)}</span>
                                            <span>•</span>
                                            <span>
                                                Index: {doc.embedding_model ? `${doc.embedding_model} (${indexingMode})` : indexingMode}
                                            </span>
                                            <span>•</span>
                                            <span>
                                                {new Date(doc.created_at).toLocaleDateString()}{" "}
                                                {new Date(doc.created_at).toLocaleTimeString()}
                                            </span>
                                        </div>
                                        {doc.processing_error && (
                                            <p className="text-xs text-destructive">
                                                {doc.processing_error}
                                            </p>
                                        )}
                                    </div>
                                </div>

                                <div className="flex items-center gap-1 shrink-0">
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        onClick={() => handlePreview(doc)}
                                        disabled={previewLoading || doc.processing_status !== "completed"}
                                        title="Preview indexed chunks"
                                    >
                                        <Eye className="w-4 h-4" />
                                    </Button>
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        onClick={() => handleDownload(doc)}
                                        title="Download original file"
                                    >
                                        <Download className="w-4 h-4" />
                                    </Button>
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        onClick={() => handleReprocess(doc)}
                                        title="Re-index file"
                                    >
                                        <RotateCw className="w-4 h-4" />
                                    </Button>
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        onClick={() => handleDelete(doc)}
                                        className="text-destructive hover:text-destructive/90"
                                        title="Delete file"
                                    >
                                        <Trash2 className="w-4 h-4" />
                                    </Button>
                                </div>
                            </div>
                        );
                    })}
                </div>
            )}

            {/* Test Retrieval Bar */}
            {documents.some((d) => d.processing_status === "completed") && (
                <div className="pt-4 border-t space-y-3">
                    <div className="text-sm font-medium">Test Knowledge Base Search</div>
                    <form onSubmit={handleTestSearch} className="flex gap-2">
                        <Input
                            placeholder="Ask a test question to preview matching chunks..."
                            value={kbQuery}
                            onChange={(e) => setKbQuery(e.target.value)}
                        />
                        <Button type="submit" variant="secondary" disabled={searchingKb || !kbQuery.trim()}>
                            {searchingKb ? <Loader2 className="w-4 h-4 animate-spin" /> : "Search"}
                        </Button>
                    </form>
                    {searchResults !== null && (
                        <div className="space-y-2">
                            <div className="text-xs text-muted-foreground">
                                {searchResults.length} result{searchResults.length !== 1 ? "s" : ""} (mode: {searchModeUsed})
                            </div>
                            {searchResults.map((hit, idx) => (
                                <div key={`${hit.document_uuid}-${hit.chunk_index}-${idx}`} className="p-3 border rounded-md bg-muted/30 space-y-1">
                                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                                        <span className="font-medium text-foreground">{hit.filename}</span>
                                        <span>
                                            chunk #{hit.chunk_index + 1} • {hit.match_type} • score {hit.score.toFixed(3)}
                                        </span>
                                    </div>
                                    <p className="text-xs whitespace-pre-wrap leading-relaxed">
                                        {hit.chunk_text}
                                    </p>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            )}

            {/* Preview Dialog */}
            <Dialog open={!!previewDoc} onOpenChange={(open) => !open && setPreviewDoc(null)}>
                <DialogContent className="max-w-2xl max-h-[80vh] overflow-y-auto">
                    <DialogHeader>
                        <DialogTitle>{previewDoc?.filename}</DialogTitle>
                        <DialogDescription>
                            Showing up to 25 indexed chunks ({previewDoc?.total_chunks} total).
                        </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-3">
                        {previewDoc?.chunks_preview?.map((chunk) => (
                            <div key={chunk.id} className="p-3 border rounded-md bg-muted/30 space-y-1">
                                <div className="flex items-center justify-between text-xs text-muted-foreground">
                                    <span>Chunk #{chunk.chunk_index + 1}</span>
                                    <span>
                                        ~{chunk.token_count} tokens • {chunk.has_embedding ? "vector + fulltext" : "fulltext"}
                                    </span>
                                </div>
                                <p className="text-sm whitespace-pre-wrap leading-relaxed">
                                    {chunk.chunk_text}
                                </p>
                            </div>
                        ))}
                    </div>
                </DialogContent>
            </Dialog>
        </div>
    );
}
