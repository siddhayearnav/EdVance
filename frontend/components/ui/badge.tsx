import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-bold whitespace-nowrap", {
  variants: {
    variant: {
      default: "border-transparent bg-brass text-rail",
      secondary: "border-transparent bg-raised text-brass",
      outline: "border-line text-foreground",
      success: "border-transparent bg-success-well text-success",
      warning: "border-transparent bg-warning-well text-warning",
      danger: "border-transparent bg-danger-well text-danger",
      info: "border-transparent bg-info-well text-info",
      neutral: "border-transparent bg-raised text-soft",
      purple: "border-transparent bg-purple-well text-purple",
    },
  },
  defaultVariants: { variant: "default" },
});

export type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>["variant"]>;

export function Badge({ className, variant, ...props }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
