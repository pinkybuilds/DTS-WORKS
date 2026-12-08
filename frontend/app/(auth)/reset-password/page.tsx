
"use client";

import Image from "next/image";
import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { supabase } from "@/lib/supabase/client";

export default function ResetPasswordPage() {
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [hasRecoverySession, setHasRecoverySession] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);

  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  useEffect(() => {
    let isActive = true;

    const checkRecoverySession = async () => {
      const {
        data: { session },
      } = await supabase.auth.getSession();

      if (isActive) {
        setHasRecoverySession(!!session);
        setIsCheckingSession(false);
      }
    };

    checkRecoverySession();

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, session) => {
      if (!isActive) return;

      if (event === "PASSWORD_RECOVERY") {
        setHasRecoverySession(true);
        setIsCheckingSession(false);
      } else if (session) {
        setHasRecoverySession(true);
        setIsCheckingSession(false);
      }
    });

    return () => {
      isActive = false;
      subscription.unsubscribe();
    };
  }, []);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    setErrorMessage("");
    setSuccessMessage("");

    if (password !== confirmPassword) {
      setErrorMessage("Your passwords do not match.");
      return;
    }

    if (password.length < 6) {
      setErrorMessage("Your password must be at least 6 characters long.");
      return;
    }

    setIsUpdating(true);

    const { error } = await supabase.auth.updateUser({
      password,
    });

    if (error) {
      setErrorMessage(error.message);
      setIsUpdating(false);
      return;
    }

    setSuccessMessage(
      "Your password has been updated successfully. You can now sign in with your new password.",
    );

    setPassword("");
    setConfirmPassword("");
    setIsUpdating(false);
  };

  return (
    <main className="min-h-screen bg-[#0B1730] text-white">
      <header className="px-6 py-6 sm:px-10 sm:py-8">
        <Link
          href="/login"
          aria-label="DTS Works login"
          className="inline-flex items-center"
        >
          <Image
            src="/branding/dts works logo real.png"
            alt="DTS Works"
            width={150}
            height={50}
            priority
            className="h-auto w-[120px] sm:w-[140px]"
          />
        </Link>
      </header>

      <section className="flex min-h-[calc(100vh-150px)] items-center justify-center px-6 pb-16 pt-8">
        <div className="w-full max-w-md">
          <div className="mb-8 text-center">
            <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
              Reset your password
            </h1>

            <p className="mt-3 text-sm text-slate-300 sm:text-base">
              Choose a new password for your DTS Works account.
            </p>
          </div>

          {isCheckingSession ? (
            <p className="text-center text-sm text-slate-300">
              Verifying your reset link...
            </p>
          ) : !hasRecoverySession ? (
            <div className="space-y-5">
              <p
                role="alert"
                className="rounded-lg border border-red-300/30 bg-red-500/10 px-4 py-3 text-sm text-red-200"
              >
                This password reset link is invalid or has expired. Please
                request a new one.
              </p>

              <Link
                href="/forgot-password"
                className="block w-full rounded-lg bg-white px-4 py-3.5 text-center text-sm font-semibold text-[#142A52] transition hover:bg-slate-100"
              >
                Request a new reset link
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-5">
              <div>
                <label
                  htmlFor="password"
                  className="mb-2 block text-sm font-medium text-slate-200"
                >
                  New password
                </label>

                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className="w-full rounded-lg border border-slate-500/50 bg-white px-4 py-3 text-base text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-[#1E3768] focus:ring-2 focus:ring-[#1E3768]/40"
                  placeholder="Enter your new password"
                />
              </div>

              <div>
                <label
                  htmlFor="confirm-password"
                  className="mb-2 block text-sm font-medium text-slate-200"
                >
                  Confirm new password
                </label>

                <input
                  id="confirm-password"
                  name="confirm-password"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={6}
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  className="w-full rounded-lg border border-slate-500/50 bg-white px-4 py-3 text-base text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-[#1E3768] focus:ring-2 focus:ring-[#1E3768]/40"
                  placeholder="Confirm your new password"
                />
              </div>

              {errorMessage && (
                <p
                  role="alert"
                  className="rounded-lg border border-red-300/30 bg-red-500/10 px-4 py-3 text-sm text-red-200"
                >
                  {errorMessage}
                </p>
              )}

              {successMessage && (
                <p
                  role="status"
                  className="rounded-lg border border-emerald-300/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200"
                >
                  {successMessage}
                </p>
              )}

              {!successMessage && (
                <button
                  type="submit"
                  disabled={isUpdating}
                  className="w-full rounded-lg bg-white px-4 py-3.5 text-sm font-semibold text-[#142A52] transition hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-white/70 focus:ring-offset-2 focus:ring-offset-[#0B1730] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {isUpdating ? "Updating password..." : "Update password"}
                </button>
              )}

              {successMessage && (
                <Link
                  href="/login"
                  className="block w-full rounded-lg bg-white px-4 py-3.5 text-center text-sm font-semibold text-[#142A52] transition hover:bg-slate-100"
                >
                  Back to sign in
                </Link>
              )}
            </form>
          )}
        </div>
      </section>
    </main>
  );
}
