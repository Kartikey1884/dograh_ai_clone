import { isNextRouterError } from "next/dist/client/components/is-next-router-error";
import { redirect } from "next/navigation";

import { getWorkflowCountApiV1WorkflowCountGet } from "@/client/sdk.gen";
import { getServerAccessToken } from "@/lib/auth/server";
import logger from "@/lib/logger";

export const dynamic = "force-dynamic";

export default async function AfterSignInPage() {
  try {
    const accessToken = await getServerAccessToken();
    if (!accessToken) {
      redirect("/auth/login");
    }

    const countResponse = await getWorkflowCountApiV1WorkflowCountGet({
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    });

    if (countResponse.data && countResponse.data.active > 0) {
      redirect("/workflow");
    }
    redirect("/workflow/create");
  } catch (error) {
    if (isNextRouterError(error)) {
      throw error;
    }
    logger.error("[AfterSignInPage] Error checking workflows:", error);
  }

  redirect("/workflow/create");
}
