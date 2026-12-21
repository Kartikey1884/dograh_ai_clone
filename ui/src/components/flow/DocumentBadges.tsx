"use client";

import { useCallback, useEffect, useState } from "react";

import { useWorkflow } from "@/app/workflow/[workflowId]/contexts/WorkflowContext";
import type { DocumentResponseSchema } from "@/client/types.gen";
import { Badge } from "@/components/ui/badge";

interface DocumentBadgesProps {
    documentUuids: string[];
    onStaleUuidsDetected?: (staleUuids: string[]) => void;
}

export function DocumentBadges({ documentUuids, onStaleUuidsDetected }: DocumentBadgesProps) {
    const { documents } = useWorkflow();
    const [selectedDocs, setSelectedDocs] = useState<DocumentResponseSchema[]>([]);

    const processDocuments = useCallback(
        (docsData: DocumentResponseSchema[]) => {
            const filtered = docsData.filter((doc) =>
                documentUuids.includes(doc.document_uuid),
            );
            setSelectedDocs(filtered);

            if (onStaleUuidsDetected) {
                const validUuids = new Set(docsData.map((d) => d.document_uuid));
                const staleUuids = documentUuids.filter((u) => !validUuids.has(u));
                if (staleUuids.length > 0) {
                    onStaleUuidsDetected(staleUuids);
                }
            }
        },
        [documentUuids, onStaleUuidsDetected],
    );

    useEffect(() => {
        if (documentUuids.length > 0 && documents !== undefined) {
            processDocuments(documents);
        } else if (documentUuids.length === 0) {
            setSelectedDocs([]);
        }
    }, [documentUuids, documents, processDocuments]);

    if (documents === undefined && documentUuids.length > 0) {
        return (
            <div className="flex flex-wrap gap-1">
                <Badge variant="outline" className="text-xs">
                    Loading...
                </Badge>
            </div>
        );
    }

    return (
        <div className="flex flex-wrap gap-1">
            {selectedDocs.map((doc) => (
                <Badge key={doc.document_uuid} variant="outline" className="text-xs">
                    {doc.filename}
                </Badge>
            ))}
        </div>
    );
}
