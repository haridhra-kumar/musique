import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";

interface AuthShellProps {
  title: string;
  subtitle: string;
  headerActionLabel?: string;
  headerActionTo?: string;
  maxWidthClass?: string;
  children: ReactNode;
  footer?: ReactNode;
}

export default function AuthShell({
  title,
  subtitle,
  headerActionLabel = "Sign in",
  headerActionTo = "/login",
  maxWidthClass = "max-w-[380px]",
  children,
  footer,
}: AuthShellProps) {
  return (
    <div className="min-h-screen flex flex-col bg-bg-primary">
      <header className="h-14 bg-[#FFFDF7] border-b border-border px-6 md:px-8 flex items-center justify-between shrink-0">
        <Link to="/" className="logo-serif text-lg flex items-center gap-2">
          <span className="diamond" aria-hidden="true" />
          musique<span>.</span>
        </Link>
        <Link
          to={headerActionTo}
          className="text-[13px] text-text-dim hover:text-[#3F7D52] transition-colors font-medium"
        >
          {headerActionLabel}
        </Link>
      </header>

      <div className="flex-1 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: "easeOut" }}
          className={`w-full ${maxWidthClass}`}
        >
          <svg
            width="100%"
            height="40"
            viewBox="0 0 380 40"
            xmlns="http://www.w3.org/2000/svg"
            className="mb-6"
            aria-hidden="true"
          >
            <polyline
              fill="none"
              stroke="#D9541E"
              strokeWidth="1.4"
              strokeDasharray="4 3"
              points="0,20 25,12 50,22 75,10 100,24 125,15 150,20 175,8 200,26 225,16 250,20 275,11 300,25 325,16 350,22 380,14"
            />
            <polyline
              fill="none"
              stroke="#3F7D52"
              strokeWidth="1.8"
              points="0,22 25,14 50,24 75,12 100,26 125,17 150,23 175,10 200,28 225,18 250,22 275,13 300,27 325,18 350,24 380,16"
            />
          </svg>

          <div className="mb-6">
            <h1 className="page-title !text-[24px]">{title}</h1>
            <p className="page-sub">{subtitle}</p>
          </div>

          {children}

          {footer && <div className="mt-6">{footer}</div>}
        </motion.div>
      </div>
    </div>
  );
}
