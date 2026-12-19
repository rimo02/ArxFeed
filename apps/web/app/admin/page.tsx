import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import Overview from "./overview";
import "./owner.css";

export const dynamic = "force-dynamic";
export const metadata = {
  title: "ArxFeed | Owner dashboard",
  robots: { index: false, follow: false },
};

export default async function Admin() {
  const token = (await cookies()).get("pf")?.value;
  if (!token || !/^[A-Za-z0-9_-]{43}$/.test(token)) redirect("/");
  const api =
    process.env.API_URL ||
    (process.env.VERCEL
      ? "https://paperflow.blackmeadow-9d0b5bf2.eastasia.azurecontainerapps.io"
      : "http://127.0.0.1:8000");
  const check = await fetch(api + "/api/v1/admin/access", {
    headers: { cookie: "pf=" + token },
    cache: "no-store",
    redirect: "error",
  });
  if (!check.ok || !(await check.json()).owner) redirect("/");
  return <Overview />;
}
