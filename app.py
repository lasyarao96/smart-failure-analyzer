import streamlit as st
import json
import re
import pandas as pd
from collections import defaultdict

# -------- PAGE CONFIG --------
st.set_page_config(page_title="Smart Failure Analyzer", layout="wide")

# -------- CUSTOM CSS --------
st.markdown(
    """
    <style>
        .main {
            background: linear-gradient(135deg, #0f172a, #020617);
            color: #e2e8f0;
        }

        .metric-card {
            padding: 20px;
            border-radius: 16px;
            background: #000000;
            text-align: center;
            box-shadow: 0 4px 15px rgba(0,0,0,0.7);
        }

        .metric-title {
            font-size: 14px;
            color: #94a3b8;
        }

        .metric-value {
            font-size: 28px;
            font-weight: bold;
        }

        .fail { color: #ef4444; }
        .pass { color: #22c55e; }
        .skip { color: #facc15; }

        .card {
            padding: 16px;
            border-radius: 16px;
            background: #1e293b;
            margin-bottom: 16px;
        }
    </style>
""",
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div style="
        background: linear-gradient(90deg, #4f8bd6, #6aa6ff);
        padding: 20px 30px;
        border-radius: 12px;
        margin-bottom: 20px;
        display: flex;
        align-items: center;
        justify-content: space-between;
    ">
        <div>
            <h1 style="margin: 0; color: white;">🧠 Smart Failure Analyzer</h1>
        </div>
        <div style="
            background: rgba(255,255,255,0.2);
            padding: 8px 16px;
            border-radius: 20px;
            color: white;
            font-size: 14px;
        ">
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

uploaded_json = st.file_uploader("Upload JSON Report", type=["json"])

GITHUB_ACTIONS_URL = (
    "https://github.com/wbd-streaming/gqa-automation/actions/workflows/run_tests.yml"
)


# -------- Helpers --------
def extract_line_number(error):
    match = re.search(r":(\d+):\d+", error)
    return match.group(1) if match else "N/A"


def normalize_error(text):
    text = text.lower().strip().split("\n")[0]
    text = re.sub(r'"element":"[^"]+"', '"element":"<id>"', text)
    text = re.sub(r"0x[0-9a-f]+", "0x<hex>", text)
    text = re.sub(r"\d+", "<num>", text)
    text = re.sub(r"/[\w\-/\.]+", "", text)
    return text.strip()


def categorize(error):
    e = error.lower()

    if "element not found after scrolling" in e or "reached end of the page" in e:
        return "🔍 Element Not Found After Scroll"

    elif "selector not found" in e:

        if any(
            x in e
            for x in [
                "signin",
                "sign in",
                "login",
                "password_textfield",
                "signinlookup",
                "signinidfirst",
                "otp",
                "resendcode",
                "ProfileGrid",
                "gisdk_signinidfirst_password_textfield",
                "Sign In",
                "Accept",
            ]
        ):
            return "🖥 Locator Not Found - Login"

        elif any(x in e for x in ["profile", "avatar", "accountinfo"]):
            return "🖥 Locator Not Found - Profile"

        elif any(x in e for x in ["settingsitem", "help", "device id"]):
            return "🖥 Locator Not Found - Settings"

        elif any(x in e for x in ["sportslens", "sportlens", "mlblens"]):
            return "🖥 Locator Not Found - Sports Lens"

        elif any(x in e for x in ["movies", "series", "lens", "homelens"]):
            return "🖥 Locator Not Found - Content Tabs"

        elif any(x in e for x in ["contentrouter", "tile"]):
            return "🖥 Locator Not Found - Content Tile"

        elif "button" in e:
            return "🖥 Locator Not Found - Button"

        elif "textview" in e or "@text" in e:
            return "🖥 Locator Not Found - Text Element"

        else:
            return "🖥 Locator Not Found - Other"

    elif "cannot convert undefined or null" in e:
        return "🐞 Code Bug"

    elif "cannot read properties of undefined" in e:
        return "🔐 Credential Issue"

    elif "download did not complete" in e or "download failed" in e:
        return "📥 Download Error"

    elif "profile not saved" in e:
        return "👤 Profile Save Error"

    elif "ppv offer not found" in e:
        return "🎬 PPV Offer Error"

    elif "profile not found" in e:
        return "👤 Profile Not Found"

    elif "timeout" in e:
        return "⏱ Timeout"

    elif "staleelementreference" in e:
        return "♻️ Stale Element"

    elif "assert" in e:
        return "❌ Assertion"

    elif "profile with name" in e and "not available" in e:
        return "👤 Profile Not Available"

    else:
        return "❓ Unknown"


def suggest_fix(error, category):
    e = error.lower()

    # -------- LOCATOR ISSUES --------
    if "selector not found" in e:
        if "timeout" in e:
            return "⏱ Element not found within time → Increase wait or add explicit wait (WebDriverWait)."

        if "xpath" in e:
            return "🔎 XPath issue → Validate locator in Appium Inspector. Check for dynamic resource-ids or text changes."

        if "content-desc" in e:
            return "📱 Content-desc might have changed → Verify accessibility id or localization differences."

        if "text" in e:
            return "🔤 Text-based locator failed → UI text may have changed or is dynamic. Avoid hardcoded text."

        return "🧭 Locator not found → Revalidate locator strategy (XPath, ID, accessibility id)."

    # -------- TIMEOUT --------
    if "timeout" in e:
        return "⏱ Timeout → App might be slow. Add waits or check API/network delays."

    # -------- STALE ELEMENT --------
    if "staleelementreference" in e:
        return "♻️ Stale element → Element refreshed in DOM. Refetch before interacting."

    # -------- CODE BUG --------
    if "cannot convert undefined or null" in e:
        return "🐞 JS error → Object is undefined. Add null checks before accessing properties."

    # -------- CREDENTIAL --------
    if "cannot read properties of undefined" in e:
        return "🔐 Likely login/session issue → Check credentials or session handling."

    # -------- DOWNLOAD --------
    if "download failed" in e:
        return "📥 Download failed → Check network, file permissions, or API response."

    # -------- ASSERTION --------
    if "assert" in e:
        return "❌ Assertion failed → Expected vs actual mismatch. Validate test data."

    #----------PROFILE NOT FOUND-----
    if "profile" in e and "not available" in e:
        return (
        "👤 Profile not available → Profile may not exist or was deleted.\n"
        "✔ Ensure profile is created before test\n"
        "✔ Avoid dynamic/random profile names without setup\n"
        "✔ Validate environment reset or test data dependency\n"
        "✔ Check if profile creation step failed earlier"
        )

    return "🛠 No clear pattern → Check logs, screenshots, and app state at failure point."


# -------- Extract --------
def extract_from_json(json_data):
    results = []

    total = passed = failed = skipped = 0

    failed_tags = set()
    skipped_tags = set()

    for feature in json_data:
        for element in feature.get("elements", []):
            total += 1

            scenario_name = element.get("name", "Unknown")

            tc_id = "N/A"
            for tag in element.get("tags", []):
                tag_name = tag.get("name", "")
                if re.match(r"^@C\d+$", tag_name):
                    tc_id = tag_name

            scenario_failed = False
            scenario_skipped = False

            for step in element.get("steps", []):
                status = step.get("result", {}).get("status")

                if status == "failed":
                    scenario_failed = True
                    failed_tags.add(tc_id)

                    results.append(
                        {
                            "scenario": scenario_name,
                            "error": step["result"].get("error_message", ""),
                            "testcase": tc_id,
                            "line": extract_line_number(
                                step["result"].get("error_message", "")
                            ),
                        }
                    )
                    break

                elif status == "skipped":
                    scenario_skipped = True
                    skipped_tags.add(tc_id)

            if scenario_failed:
                failed += 1
            elif scenario_skipped:
                skipped += 1
            else:
                passed += 1

    return results, total, passed, failed, skipped, failed_tags, skipped_tags


# -------- MAIN --------
if uploaded_json:

    json_data = json.load(uploaded_json)
    (
        failures,
        total_tests,
        passed_tc,
        failed_tc,
        skipped_tc,
        failed_tags,
        skipped_tags,
    ) = extract_from_json(json_data)

    # -------- DASHBOARD --------
    col1, col2, col3, col4 = st.columns(4)

    col1.markdown(
        f"""<div class="metric-card"><div class="metric-title">TOTAL</div><div class="metric-value">🧪 {total_tests}</div></div>""",
        unsafe_allow_html=True,
    )
    col2.markdown(
        f"""<div class="metric-card"><div class="metric-title">PASSED</div><div class="metric-value pass">✅ {passed_tc}</div></div>""",
        unsafe_allow_html=True,
    )
    col3.markdown(
        f"""<div class="metric-card"><div class="metric-title">FAILED</div><div class="metric-value fail">❌ {failed_tc}</div></div>""",
        unsafe_allow_html=True,
    )
    col4.markdown(
        f"""<div class="metric-card"><div class="metric-title">SKIPPED</div><div class="metric-value skip">⚠️ {skipped_tc}</div></div>""",
        unsafe_allow_html=True,
    )

    # -------- NEW SECTION --------
    st.subheader("🏷 Test Case Tags Overview")

    st.markdown("### ❌ Failed Test Cases")
    if failed_tags:
        st.code(f'"{" or ".join(sorted(failed_tags))}"')
    else:
        st.success("No failed test cases 🎉")

    st.markdown("### ⚠️ Skipped Test Cases")
    if skipped_tags:
        st.code(f'"{" or ".join(sorted(skipped_tags))}"')
    else:
        st.success("No skipped test cases 👍")

    # -------- HEALTH --------
    health_score = (passed_tc / total_tests) * 100 if total_tests else 0

    if health_score >= 90:
        st.success(f"🟢 Health Score: {health_score:.1f}%")
    elif health_score >= 70:
        st.warning(f"🟡 Health Score: {health_score:.1f}%")
    else:
        st.error(f"🔴 Health Score: {health_score:.1f}%")

    # -------- REST OF YOUR CODE (UNCHANGED) --------
    clusters = defaultdict(list)
    for f in failures:
        norm = normalize_error(f["error"])
        clusters[norm].append(f)

    sorted_clusters = sorted(clusters.items(), key=lambda x: len(x[1]), reverse=True)

    st.subheader("📊 Failure Insights")

    for norm_error, items in sorted_clusters:
        category = categorize(items[0]["error"])

        st.markdown(f"### {category}")
        st.markdown("<div class='card'>", unsafe_allow_html=True)

        st.write(f"🔥 {len(items)} occurrences")
        st.code(items[0]["error"].split("\n")[0])

        with st.expander("📜 View Full Error"):
            st.code(items[0]["error"])

        tc_ids = sorted(set(i["testcase"] for i in items if i["testcase"] != "N/A"))

        if tc_ids:
            st.markdown("**🧪 Test Cases (Rerun Format):**")
            st.code(f'"{" or ".join(tc_ids)}"')
            st.link_button("🚀 Rerun These", GITHUB_ACTIONS_URL)

        st.info(suggest_fix(items[0]["error"], category))

        with st.expander(f"📂 View {len(items)} Scenarios"):
            for i in items:
                st.write(f"- {i['scenario']} (TC: {i['testcase']}, Line: {i['line']})")

        st.markdown("</div>", unsafe_allow_html=True)

    st.subheader("📋 Failure Summary")

    top_n = st.slider("Top N Failures", 1, 10, 3)

    total_failures = sum(len(items) for _, items in sorted_clusters)
    top_failures = sorted_clusters[:top_n]

    summary = []

    for norm, items in top_failures:
        count = len(items)
        pct = (count / total_failures) * 100

        summary.append(
            {
                "Error": items[0]["error"].split("\n")[0],
                "Count": count,
                "Impact %": f"{pct:.1f}%",
            }
        )

    df = pd.DataFrame(summary)

    styled_df = df.style.set_properties(**{
        'color': '#e2e8f0',
        'background-color': '#0f172a'
    }).set_table_styles([
        {
            'selector': 'th',
            'props': [
                ('background-color', '#1e293b'),
                ('color', '#f8fafc'),
                ('font-weight', 'bold'),
                ('font-size', '14px'),
                ('text-align', 'left')
            ]
        },
        {
            'selector': 'td',
            'props': [
                ('padding', '8px')
            ]
        }
    ])

    st.table(df)

else:
    st.info("Upload a JSON report to begin analysis.")
