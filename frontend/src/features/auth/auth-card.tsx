import * as React from "react";

import { Card, CardContent, CardHeader } from "@/components/ui/card";

interface AuthCardProps {
  title: string;
  description: string;
  children: React.ReactNode;
  footer: React.ReactNode;
}

export function AuthCard({ title, description, children, footer }: AuthCardProps) {
  return (
    <Card className="border-border-strong">
      <CardHeader className="gap-2 pb-4 text-center">
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="text-muted-foreground text-sm">{description}</p>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">{children}</CardContent>
      <div className="text-muted-foreground border-t px-6 py-4 text-center text-sm">{footer}</div>
    </Card>
  );
}
