import * as React from "react";
import { Slot } from "radix-ui";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[9px] text-sm font-bold transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        default: "bg-brass text-rail hover:bg-brass-hover disabled:bg-raised disabled:text-soft disabled:opacity-100",
        destructive: "bg-danger-well text-danger hover:bg-danger-well/70 border border-danger/30",
        outline: "border border-control bg-raised hover:bg-line text-foreground",
        secondary: "bg-raised text-brass hover:bg-line",
        ghost: "hover:bg-raised text-foreground",
        link: "text-brass underline-offset-4 hover:underline",
        success: "bg-success-well text-success hover:bg-success-well/70 border border-success/30",
      },
      size: { default: "h-10 px-4 py-2", sm: "h-8 rounded-[8px] px-3 text-xs", lg: "h-11 px-6", icon: "size-10" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild = false, loading, children, disabled, ...props }, ref) => {
  const Comp = asChild ? Slot.Root : "button";
  return (
    <Comp className={cn(buttonVariants({ variant, size, className }))} ref={ref} disabled={disabled || loading} {...props}>
      {asChild ? children : (<>{loading && <span className="size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />}{children}</>)}
    </Comp>
  );
});
Button.displayName = "Button";
export { buttonVariants };
