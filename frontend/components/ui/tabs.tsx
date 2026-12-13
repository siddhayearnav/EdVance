"use client";
import * as React from "react";
import { Tabs as T } from "radix-ui";
import { cn } from "@/lib/utils";

export const Tabs = T.Root;
export function TabsList({ className, ...p }: React.ComponentProps<typeof T.List>) {
  return <T.List className={cn("inline-flex h-10 items-center gap-1 overflow-x-auto rounded-[10px] border border-line bg-rail p-1 text-muted-foreground h-11 max-w-full", className)} {...p} />;
}
export function TabsTrigger({ className, ...p }: React.ComponentProps<typeof T.Trigger>) {
  return (
    <T.Trigger
      className={cn("inline-flex items-center gap-1.5 whitespace-nowrap rounded-[8px] px-3 py-1.5 text-sm font-bold transition-colors hover:text-foreground data-[state=active]:bg-raised data-[state=active]:text-brass", className)}
      {...p}
    />
  );
}
export function TabsContent({ className, ...p }: React.ComponentProps<typeof T.Content>) {
  return <T.Content className={cn("mt-4 focus-visible:outline-none", className)} {...p} />;
}
