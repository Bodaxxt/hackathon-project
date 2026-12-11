import { expect, test, type Page } from "@playwright/test";

async function mockBackendApi(page: Page) {
  const farms: Array<Record<string, unknown>> = [];

  await page.route("**/api/v1/auth/request-otp", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        message: "OTP generated successfully.",
        expires_in: 300,
        dev_otp: "123456",
      }),
    });
  });

  await page.route("**/api/v1/auth/verify-otp", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        access_token: "test-access-token",
        refresh_token: "test-refresh-token",
        token_type: "bearer",
        user: {
          id: "00000000-0000-4000-8000-000000000001",
          phone: "+201012345678",
          name: "الحاج محمود",
          language: "ar",
          role: "farmer",
        },
      }),
    });
  });

  await page.route("**/api/v1/auth/me", async (route) => {
    const req = route.request();
    if (req.method() === "PATCH") {
      const body = req.postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "00000000-0000-4000-8000-000000000001",
          phone: "+201012345678",
          name: body.name ?? "الحاج محمود",
          language: body.language ?? "ar",
          role: "farmer",
        }),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: "{}",
    });
  });

  await page.route("**/api/v1/farms**", async (route) => {
    const req = route.request();
    if (req.method() === "POST") {
      const body = req.postDataJSON() as Record<string, unknown>;
      const created = {
        id: "11111111-1111-4111-8111-111111111199",
        user_id: "00000000-0000-4000-8000-000000000001",
        name: body.name,
        geom_geojson: body.geom_geojson,
        centroid_geojson: { type: "Point", coordinates: [31.2367, 30.0454] },
        area_ha: 4.25,
        soil_type: body.soil_type ?? null,
        notes: body.notes ?? null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        crops: [],
      };
      farms.push(created);
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify(created),
      });
      return;
    }

    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: farms,
        total: farms.length,
        page: 1,
        page_size: 20,
      }),
    });
  });
}

async function loginThroughUi(page: Page) {
  await page.goto("/login");
  await page.locator("#phone-input").fill("01012345678");
  await page
    .getByRole("button", { name: /إرسال رمز التحقق|Send verification code/ })
    .click();

  await expect(page).toHaveURL(/\/verify/);
  const otpInputs = page.locator("input[aria-label^='OTP digit']");
  await otpInputs.nth(0).fill("1");
  await otpInputs.nth(1).fill("2");
  await otpInputs.nth(2).fill("3");
  await otpInputs.nth(3).fill("4");
  await otpInputs.nth(4).fill("5");
  await otpInputs.nth(5).fill("6");
  await page
    .getByRole("button", { name: /تأكيد والدخول|Verify & continue/ })
    .click();

  await expect(page).toHaveURL(/\/dashboard/);
}

test.describe("Sprint 1 Auth & Farm Registry E2E", () => {
  test("login flow end-to-end lands on dashboard", async ({ page }) => {
    await mockBackendApi(page);
    await loginThroughUi(page);

    await expect(page.getByText(/أهلاً الحاج محمود/)).toBeVisible();
    await expect(page.getByText(/لسه مفيش مزارع/)).toBeVisible();
  });

  test("create farm with map polygon appears in farms list", async ({
    page,
  }) => {
    await mockBackendApi(page);
    await loginThroughUi(page);

    await page.goto("/farms/new");
    await page.locator("#farm-name").fill("أرض الترعة البحرية");

    const map = page.getByTestId("farm-map");
    await expect(map).toBeVisible();
    const box = await map.boundingBox();
    expect(box).not.toBeNull();
    if (box) {
      await page.mouse.click(box.x + 80, box.y + 80);
      await page.mouse.click(box.x + 180, box.y + 80);
      await page.mouse.click(box.x + 130, box.y + 160);
    }

    await page.getByRole("button", { name: /حفظ المزرعة|Save farm/ }).click();
    await expect(page).toHaveURL(/\/farms$/);
    await expect(page.getByText("أرض الترعة البحرية")).toBeVisible();
  });

  test("language toggle switches dir attribute and UI copy", async ({
    page,
  }) => {
    await mockBackendApi(page);
    await page.goto("/login");

    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.locator("html")).toHaveAttribute("lang", "ar");

    await page.getByTestId("language-toggle").click();

    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  });
});
