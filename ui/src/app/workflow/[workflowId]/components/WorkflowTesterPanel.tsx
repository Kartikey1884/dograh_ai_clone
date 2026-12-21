"use client";

import { Loader2, Mic, Phone, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { createWorkflowRunApiV1WorkflowWorkflowIdRunsPost } from "@/client/sdk.gen";
import { OnboardingTooltip } from "@/components/onboarding/OnboardingTooltip";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { WORKFLOW_RUN_MODES } from "@/constants/workflowRunModes";
import { useOnboarding } from "@/context/OnboardingContext";
import { useAuth } from "@/lib/auth";
import { cn, getRandomId } from "@/lib/utils";

import { EmbeddedVoiceTester } from "./workflow-tester/EmbeddedVoiceTester";
import { DisabledNotice, EmptyState } from "./workflow-tester/shared";
import type { WorkflowRuntimeNodeTransition } from "./workflow-tester/types";
import { extractSdkErrorMessage, getErrorMessage } from "./workflow-tester/utils";

interface WorkflowTesterPanelProps {
    workflowId: number;
    initialContextVariables?: Record<string, string>;
    disabled: boolean;
    disabledReason: string | null;
    showWebCallOnboarding?: boolean;
    isVisible?: boolean;
    className?: string;
    onClose?: () => void;
    onRuntimeNodeTransition?: (transition: WorkflowRuntimeNodeTransition) => void;
}

export function WorkflowTesterPanel({
    workflowId,
    initialContextVariables,
    disabled,
    disabledReason,
    showWebCallOnboarding = false,
    isVisible = true,
    className,
    onClose,
    onRuntimeNodeTransition,
}: WorkflowTesterPanelProps) {
    const auth = useAuth();
    const { hasSeenTooltip, markTooltipSeen, markActionCompleted } = useOnboarding();
    const { isAuthenticated, loading: authLoading, getAccessToken } = auth;
    const [accessToken, setAccessToken] = useState<string | null>(null);
    const [voiceRunId, setVoiceRunId] = useState<number | null>(null);
    const [creatingVoiceRun, setCreatingVoiceRun] = useState(false);
    const [tokenReady, setTokenReady] = useState(false);
    const runTestButtonRef = useRef<HTMLButtonElement>(null);

    useEffect(() => {
        let ignore = false;

        const hydrateAccessToken = async () => {
            if (!isAuthenticated || authLoading) return;
            try {
                const token = await getAccessToken();
                if (!ignore) {
                    setAccessToken(token);
                }
            } catch (error) {
                if (!ignore) {
                    toast.error(getErrorMessage(error));
                }
            } finally {
                if (!ignore) {
                    setTokenReady(true);
                }
            }
        };

        if (authLoading) {
            return;
        }

        if (!isAuthenticated) {
            setTokenReady(true);
            return;
        }

        hydrateAccessToken();

        return () => {
            ignore = true;
        };
    }, [authLoading, getAccessToken, isAuthenticated]);

    const createVoiceRun = useCallback(async () => {
        if (!accessToken || disabled) return;
        setCreatingVoiceRun(true);
        try {
            const response = await createWorkflowRunApiV1WorkflowWorkflowIdRunsPost({
                path: { workflow_id: workflowId },
                body: {
                    mode: WORKFLOW_RUN_MODES.SMALL_WEBRTC,
                    name: `WR-${getRandomId()}`,
                },
            });

            if (response.error || !response.data?.id) {
                throw new Error(extractSdkErrorMessage(response.error, "Failed to create browser test run"));
            }

            markActionCompleted("web_call_started");
            markTooltipSeen("web_call");
            setVoiceRunId(response.data.id);
        } catch (error) {
            toast.error(getErrorMessage(error));
        } finally {
            setCreatingVoiceRun(false);
        }
    }, [accessToken, disabled, markActionCompleted, markTooltipSeen, workflowId]);

    const authUnavailableReason = tokenReady && !accessToken
        ? "Authentication is required before testing can start."
        : null;
    const effectiveDisabledReason = disabledReason ?? authUnavailableReason;
    const testerBlocked = disabled || authUnavailableReason !== null;
    const showRunTestTooltip =
        showWebCallOnboarding &&
        isVisible &&
        !voiceRunId &&
        tokenReady &&
        !!accessToken &&
        !testerBlocked &&
        !hasSeenTooltip("web_call");

    return (
        <div className={cn("flex h-full min-h-0 flex-col bg-background", className)}>
            <div className="border-b border-border/70 px-4 py-3">
                <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2 text-sm font-medium">
                        <Mic className="h-4 w-4 text-primary" />
                        Voice Tester
                    </div>
                    {onClose ? (
                        <Button
                            variant="ghost"
                            size="icon"
                            onClick={onClose}
                            className="shrink-0 text-muted-foreground hover:text-foreground"
                            aria-label="Close tester panel"
                        >
                            <X className="h-4 w-4" />
                        </Button>
                    ) : null}
                </div>
            </div>

            <div className="min-h-0 flex-1 px-4 py-4">
                <div className="flex h-full min-h-0 flex-col gap-3">
                    {!tokenReady ? (
                        <div className="space-y-4">
                            <Skeleton className="h-14 rounded-xl" />
                            <Skeleton className="h-80 rounded-xl" />
                        </div>
                    ) : !accessToken ? (
                        <DisabledNotice
                            reason={authUnavailableReason ?? "Authentication is required before browser tests can start."}
                        />
                    ) : voiceRunId ? (
                        <EmbeddedVoiceTester
                            workflowId={workflowId}
                            workflowRunId={voiceRunId}
                            initialContextVariables={initialContextVariables}
                            accessToken={accessToken}
                            onReset={() => setVoiceRunId(null)}
                            onNodeTransition={onRuntimeNodeTransition}
                        />
                    ) : (
                        <>
                            {effectiveDisabledReason ? <DisabledNotice reason={effectiveDisabledReason} /> : null}
                            <EmptyState
                                icon={<Phone className="h-7 w-7" />}
                                title="Call this agent in the browser"
                                description="Test your voice agent over a live WebRTC audio session."
                                action={
                                    <Button
                                        ref={runTestButtonRef}
                                        onClick={createVoiceRun}
                                        disabled={creatingVoiceRun || testerBlocked}
                                    >
                                        {creatingVoiceRun ? (
                                            <>
                                                <Loader2 className="h-4 w-4 animate-spin" />
                                                Starting test...
                                            </>
                                        ) : (
                                            <>
                                                <Phone className="h-4 w-4" />
                                                Run Test
                                            </>
                                        )}
                                    </Button>
                                }
                            />
                        </>
                    )}
                </div>
            </div>

            <OnboardingTooltip
                targetRef={runTestButtonRef}
                title="Try Your First Web Call"
                message="Start a browser call here to hear the agent, inspect the transcript, and validate your voice workflow."
                onDismiss={() => markTooltipSeen("web_call")}
                showNext={false}
                isVisible={showRunTestTooltip}
            />
        </div>
    );
}
