
"use client";

import Image from "next/image";
import Link from "next/link";
import { FormEvent, useState } from "react";

import { supabase } from "@/lib/supabase/client";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [isSending, setIsSending] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    setErrorMessage("");
    setSuccessMessage("");
    setIsSending(true);

    const { error } = await supabase.auth.resetPasswordForEmail(
      email.trim(),
      {
        redirectTo: `${window.location.origin}/reset-password`,
      },
    );

    if (error) {
      setErrorMessage(error.message);
      setIsSending(false);
      return;
    }

    setSuccessMessage(
      "If an account exists with that email address, a password reset link will be sent. Please check your inbox.",
    );

    setIsSending(false);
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
              Forgot your password?
            </h1>

            <p className="mt-3 text-sm text-slate-300 sm:text-base">
              Enter the email address associated with your DTS Works account.
              We&apos;ll send you a link to reset your password.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label
                htmlFor="email"
                className="mb-2 block text-sm font-medium text-slate-200"
              >
                Email address
              </label>

              <input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="w-full rounded-lg border border-slate-500/50 bg-white px-4 py-3 text-base text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-[#1E3768] focus:ring-2 focus:ring-[#1E3768]/40"
                placeholder="you@example.com"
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

            <button
              type="submit"
              disabled={isSending}
              className="w-full rounded-lg bg-white px-4 py-3.5 text-sm font-semibold text-[#142A52] transition hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-white/70 focus:ring-offset-2 focus:ring-offset-[#0B1730] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSending ? "Sending..." : "Send reset link"}
            </button>
          </form>

          <p className="mt-7 text-center text-sm text-slate-300">
            Remember your password?{" "}
            <Link
              href="/login"
              className="font-medium text-white underline underline-offset-4 transition hover:text-slate-200"
            >
              Back to sign in
            </Link>
          </p>
        </div>
      </section>
    </main>
  );
}
