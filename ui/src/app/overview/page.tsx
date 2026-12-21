"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function OverviewPage() {
  return (
    <div className="container mx-auto px-4 py-8">
      <div className="max-w-4xl mx-auto">
        <Card className="mb-8">
          <CardHeader>
            <CardTitle className="text-3xl">Welcome to Dograh Clone</CardTitle>
            <CardDescription className="text-lg mt-2">
              Build, configure, test, and embed voice AI agents with your own model API keys and custom tools.
            </CardDescription>
          </CardHeader>
        </Card>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Voice Agents</CardTitle>
              <CardDescription>
                Design multi-step voice workflows and test them live via WebRTC in your browser.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild>
                <Link href="/workflow">Go to Agents</Link>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Models (BYOK)</CardTitle>
              <CardDescription>
                Configure your LLM, TTS, STT, and Realtime voice providers using your own API keys.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/model-configurations">Configure Models</Link>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Tools & MCP</CardTitle>
              <CardDescription>
                Attach HTTP API calls, MCP servers, calculator, or custom end-call actions to your agents.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/tools">Manage Tools</Link>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Recordings</CardTitle>
              <CardDescription>
                Upload pre-recorded audio prompts for greetings and node transitions.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/recordings">Manage Recordings</Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
