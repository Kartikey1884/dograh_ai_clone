/**
 * Voice workflow run mode constants.
 */
export const WORKFLOW_RUN_MODES = {
    WEBRTC: 'webrtc',
    SMALL_WEBRTC: 'smallwebrtc',
} as const;

export type WorkflowRunMode = typeof WORKFLOW_RUN_MODES[keyof typeof WORKFLOW_RUN_MODES];
