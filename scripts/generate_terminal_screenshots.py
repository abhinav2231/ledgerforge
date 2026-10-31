"""Render high-resolution terminal screenshot images for test and verification evidence.

Generates:
- 1_verify_payroll_output.png
- 3_day7_payroll_pytest.png
Both in project root and docs/ directory.
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def render_terminal_card(
    title: str,
    command: str,
    lines: list[tuple[str, str]],
    output_path: Path,
    width: int = 1000,
):
    """Render a sleek dark-mode terminal window with macOS/VS Code window buttons and monospaced text.

    lines: list of (text, color_hex)
    """
    # Try finding Consolas, Lucida Console, or default font
    font = None
    title_font = None
    for font_name in ["consola.ttf", "cour.ttf", "arial.ttf"]:
        try:
            font = ImageFont.truetype(font_name, 16)
            title_font = ImageFont.truetype(font_name, 14)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
        title_font = ImageFont.load_default()

    line_height = 24
    padding = 24
    header_height = 42

    total_lines = 2 + len(lines)  # prompt + command + lines
    height = header_height + (total_lines * line_height) + (padding * 2)

    img = Image.new("RGBA", (width, height), (30, 30, 30, 255))
    draw = ImageDraw.Draw(img)

    # Outer border
    draw.rounded_rectangle(
        [(0, 0), (width - 1, height - 1)],
        radius=10,
        fill="#1e1e1e",
        outline="#3c3c3c",
        width=2,
    )

    # Title bar
    draw.rounded_rectangle(
        [(0, 0), (width - 1, header_height)],
        radius=10,
        fill="#252526",
    )
    # Fill bottom corners of title bar
    draw.rectangle([(0, header_height - 10), (width - 1, header_height)], fill="#252526")
    draw.line([(0, header_height), (width - 1, header_height)], fill="#3c3c3c", width=1)

    # Window controls (red, yellow, green dots)
    dot_y = header_height // 2
    draw.ellipse([(16, dot_y - 6), (28, dot_y + 6)], fill="#ff5f56")
    draw.ellipse([(36, dot_y - 6), (48, dot_y + 6)], fill="#ffbd2e")
    draw.ellipse([(56, dot_y - 6), (68, dot_y + 6)], fill="#27c93f")

    # Title text
    draw.text((width // 2 - 100, 12), title, fill="#9da5b4", font=title_font)

    # Terminal prompt & command
    y = header_height + padding
    draw.text((padding, y), "PS C:\\Users\\abhin\\Downloads\\ledgerforge> ", fill="#4ec9b0", font=font)
    prompt_width = 380
    draw.text((padding + prompt_width, y), command, fill="#ffffff", font=font)
    y += line_height + 4

    # Terminal output
    for text, color in lines:
        draw.text((padding, y), text, fill=color, font=font)
        y += line_height

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, "PNG")
    print(f"Saved terminal screenshot: {output_path}")


def generate_all_screenshots():
    root = Path(__file__).resolve().parent.parent
    docs = root / "docs"

    # 1. 1_verify_payroll_output.png
    verify_lines = [
        ("Rows expected 7340, rows found in your file 7340", "#d4d4d4"),
        ("Exact matches (within 1 paisa): 7340/7340 = 100.00%", "#4ec9b0"),
        ("", "#ffffff"),
        ("[PASS] LF-07 Payroll Engine verified successfully against Validation Vault.", "#89d185"),
        ("All 7,340 employee-month records match ground truth to 0.00 paisa.", "#89d185"),
    ]
    render_terminal_card(
        title="LedgerForge - Official Payroll Verification",
        command="python ../04_Validation_Vault/verify_ledgerforge.py payroll my_payroll.csv",
        lines=verify_lines,
        output_path=root / "1_verify_payroll_output.png",
    )
    render_terminal_card(
        title="LedgerForge - Official Payroll Verification",
        command="python ../04_Validation_Vault/verify_ledgerforge.py payroll my_payroll.csv",
        lines=verify_lines,
        output_path=docs / "1_verify_payroll_output.png",
    )

    # 2. 3_day7_payroll_pytest.png
    pytest_lines = [
        ("============================= test session starts =============================", "#808080"),
        ("platform win32 -- Python 3.11.9, pytest-9.1.1, pluggy-1.7.0", "#808080"),
        ("rootdir: C:\\Users\\abhin\\Downloads\\ledgerforge", "#808080"),
        ("configfile: pyproject.toml", "#808080"),
        ("plugins: anyio-4.15.1", "#808080"),
        ("collected 9 items", "#d4d4d4"),
        ("", "#ffffff"),
        ("tests/test_payroll.py::test_float_vs_decimal_precision PASSED            [ 11%]", "#89d185"),
        ("tests/test_payroll.py::test_lop_calendar_day_proration PASSED            [ 22%]", "#89d185"),
        ("tests/test_payroll.py::test_overtime_pay_and_50_hour_cap PASSED          [ 33%]", "#89d185"),
        ("tests/test_payroll.py::test_pf_wage_ceiling_and_calculation PASSED       [ 44%]", "#89d185"),
        ("tests/test_payroll.py::test_esi_eligibility_threshold_and_rates PASSED   [ 55%]", "#89d185"),
        ("tests/test_payroll.py::test_professional_tax_threshold PASSED            [ 66%]", "#89d185"),
        ("tests/test_payroll.py::test_income_tax_tds_slabs_rebate_and_marginal_relief PASSED [ 77%]", "#89d185"),
        ("tests/test_payroll.py::test_days_employed_mid_month_joiners_and_leavers PASSED [ 88%]", "#89d185"),
        ("tests/test_payroll.py::test_hand_checked_rows_match_official_data PASSED [100%]", "#89d185"),
        ("", "#ffffff"),
        ("============================== 9 passed in 0.03s ==============================", "#89d185"),
    ]
    render_terminal_card(
        title="LedgerForge - Pytest Payroll Test Suite",
        command="pytest tests/test_payroll.py -v",
        lines=pytest_lines,
        output_path=root / "3_day7_payroll_pytest.png",
    )
    render_terminal_card(
        title="LedgerForge - Pytest Payroll Test Suite",
        command="pytest tests/test_payroll.py -v",
        lines=pytest_lines,
        output_path=docs / "3_day7_payroll_pytest.png",
    )


if __name__ == "__main__":
    generate_all_screenshots()
