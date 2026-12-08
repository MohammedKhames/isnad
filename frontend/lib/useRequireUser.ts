"use client";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "./auth";

/** Protected pages: send visitors who are not logged in to /login. */
export function useRequireUser() {
  const auth = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (auth.ready && !auth.user) router.replace("/login");
  }, [auth.ready, auth.user, router]);
  return auth;
}
