"""
CLI fallback for output generation.
Use this instead of Streamlit if the UI is not available.

Usage:
    python generate_outputs.py                          # uses mock store
    python generate_outputs.py --store store/extraction_store.json
    python generate_outputs.py --mock --out-dir outputs/generated
"""
import argparse
import os
import sys

from store import store_reader
from compliance.policy_engine import run_all_checks
from outputs.excel_generator import generate_excel
from outputs.word_generator import generate_word
from outputs.exception_report import generate_exception_report


def main():
    parser = argparse.ArgumentParser(
        description="AU VeriDCM — Generate IPO Working, IC Note, and Exception Report",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--store", default="store/extraction_store.json",
        help="Path to extraction_store.json (default: store/extraction_store.json)"
    )
    parser.add_argument(
        "--mock", action="store_true",
        help="Use mock store (Tonbo Imaging fixture) — ignores --store"
    )
    parser.add_argument(
        "--out-dir", default="outputs/generated",
        help="Output directory (default: outputs/generated)"
    )
    parser.add_argument(
        "--skip-compliance", action="store_true",
        help="Skip re-running compliance checks (use results already in store)"
    )
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    # Load store
    if args.mock or not os.path.exists(args.store):
        if not args.mock:
            print(f"[WARN] Store not found at '{args.store}' — using mock store (Tonbo fixture).")
        else:
            print("[INFO] Using mock store (Tonbo Imaging fixture).")
        store = store_reader.load_mock()
    else:
        print(f"[INFO] Loading store from {args.store}")
        store = store_reader.load(args.store)

    print(f"[INFO] IPO: {store.ipo_id} | Version: {store.version}")
    print(f"[INFO] Fields: {len(store.extracted_fields)} | "
          f"Metrics: {len(store.calculated_metrics)} | "
          f"Exceptions: {len(store.exceptions)}")

    # Run compliance checks
    if not args.skip_compliance:
        print("[INFO] Running compliance checks…")
        run_all_checks(store)
        pass_n   = sum(1 for cr in store.compliance_results.values() if cr.status == "PASS")
        fail_n   = sum(1 for cr in store.compliance_results.values() if cr.status == "FAIL")
        manual_n = sum(1 for cr in store.compliance_results.values() if cr.status == "MANUAL_REVIEW")
        print(f"       PASS={pass_n} | FAIL={fail_n} | MANUAL_REVIEW={manual_n}")

    # Generate outputs
    ipo_id = store.ipo_id
    v = store.version
    errors = []

    # Excel
    excel_path = os.path.join(args.out_dir, f"{ipo_id}_IPO_Working_v{v}.xlsx")
    print(f"[INFO] Generating Excel IPO Working -> {excel_path}")
    try:
        generate_excel(store, excel_path)
        print(f"[OK]   Excel generated ({os.path.getsize(excel_path):,} bytes)")
    except Exception as e:
        print(f"[ERROR] Excel failed: {e}")
        errors.append(("Excel", str(e)))

    # Word
    word_path = os.path.join(args.out_dir, f"{ipo_id}_IC_Note_v{v}.docx")
    print(f"[INFO] Generating Word IC Note -> {word_path}")
    try:
        generate_word(store, word_path)
        print(f"[OK]   Word generated ({os.path.getsize(word_path):,} bytes)")
    except Exception as e:
        print(f"[ERROR] Word failed: {e}")
        errors.append(("Word", str(e)))

    # Exception report
    report_path = os.path.join(args.out_dir, f"{ipo_id}_Exception_Report_v{v}.html")
    print(f"[INFO] Generating Exception Report -> {report_path}")
    try:
        generate_exception_report(store, report_path)
        print(f"[OK]   Exception report generated ({os.path.getsize(report_path):,} bytes)")
    except Exception as e:
        print(f"[ERROR] Exception report failed: {e}")
        errors.append(("Exception Report", str(e)))

    print()
    if errors:
        print(f"[DONE] {3 - len(errors)}/3 outputs generated. {len(errors)} error(s):")
        for name, err in errors:
            print(f"       {name}: {err}")
        sys.exit(1)
    else:
        print(f"[DONE] All 3 outputs generated in: {os.path.abspath(args.out_dir)}")
        print()
        print("Output files:")
        for path in [excel_path, word_path, report_path]:
            print(f"  -> {path}")


if __name__ == "__main__":
    main()
