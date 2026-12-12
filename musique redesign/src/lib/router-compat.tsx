// Small adapter so the imported pages keep their react-router-style API on top of TanStack Router.
import {
  Outlet as TsOutlet,
  useLocation,
  useParams as useTsParams,
  useRouter,
} from "@tanstack/react-router";
import { useCallback, useEffect, type AnchorHTMLAttributes, type MouseEvent, type ReactNode } from "react";

export const Outlet = TsOutlet;

export function useNavigate() {
  const router = useRouter();
  return useCallback(
    (to: string | number, opts?: { replace?: boolean }) => {
      if (typeof to === "number") {
        window.history.go(to);
        return;
      }
      void router.navigate({ href: to, replace: opts?.replace ?? false });
    },
    [router],
  );
}

export function useParams<T extends Record<string, string | undefined> = Record<string, string | undefined>>(): Partial<T> {
  const params: unknown = useTsParams({ strict: false } as never);
  return params as Partial<T>;
}

export function useSearchParams(): [URLSearchParams] {
  const loc = useLocation();
  return [new URLSearchParams(loc.searchStr)];
}

export function Navigate({ to, replace }: { to: string; replace?: boolean }) {
  const navigate = useNavigate();
  useEffect(() => {
    navigate(to, { replace: replace ?? false });
  }, [navigate, to, replace]);
  return null;
}

type LinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href" | "className" | "children"> & {
  to: string;
  replace?: boolean;
  className?: string;
  children?: ReactNode;
};

export function Link({ to, replace, onClick, ...rest }: LinkProps) {
  const navigate = useNavigate();
  const handle = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e);
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    navigate(to, { replace: replace ?? false });
  };
  return <a href={to} onClick={handle} {...rest} />;
}

type NavLinkProps = Omit<LinkProps, "className" | "children"> & {
  end?: boolean;
  className?: string | ((s: { isActive: boolean }) => string);
  children?: ReactNode | ((s: { isActive: boolean }) => ReactNode);
};

export function NavLink({ end, className, children, to, ...rest }: NavLinkProps) {
  const { pathname } = useLocation();
  const isActive = end || to === "/" ? pathname === to : pathname === to || pathname.startsWith(`${to}/`);
  return (
    <Link
      to={to}
      {...rest}
      className={typeof className === "function" ? className({ isActive }) : className ?? ""}
      aria-current={isActive ? "page" : undefined}
    >
      {typeof children === "function" ? children({ isActive }) : children}
    </Link>
  );
}
