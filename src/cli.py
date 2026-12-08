"""
Command-line interface for TS.48 v7 Profile Validator.

Provides CLI commands for profile validation and reference inspection.
"""

import json
import sys
import click
from pathlib import Path


def _utf8_console() -> None:
    """Windows consoles default to a legacy code page that cannot print the difference marks."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure') and (stream.encoding or '').lower().replace('-', '') != 'utf8':
            try:
                stream.reconfigure(encoding='utf-8', errors='replace')
            except Exception:
                pass

try:
    from . import __version__ as _VERSION
    from . import app_service as svc
    from .baseline import build_reference
    from .diff import VERDICT_DIFFERS, VERDICT_INCOMPLETE, VERDICT_MATCH, VERDICT_TEXT
    from .euicc import euicc_rows
    from .exporters import SecretLeakError, critical_rows
    from .reference_loader import load_reference, validate_reference_self_consistency
except ImportError:
    _VERSION = '2.0.0'
    import app_service as svc
    from baseline import build_reference
    from diff import VERDICT_DIFFERS, VERDICT_INCOMPLETE, VERDICT_MATCH, VERDICT_TEXT
    from euicc import euicc_rows
    from exporters import SecretLeakError, critical_rows
    from reference_loader import load_reference, validate_reference_self_consistency


@click.group()
@click.version_option(version=_VERSION)
def cli():
    """TS.48 eSIM Profile Inspector: read every file of an eSIM/UICC profile and compare it
    with the GSMA TS.48 v7 Generic Test Profile or another profile. Read-only."""


EXIT_CODES = {VERDICT_MATCH: 0, VERDICT_DIFFERS: 1, VERDICT_INCOMPLETE: 2}

_source_options = [
    click.option('--input', '-i', 'input_path', help='Dump or package to check (JSON, text, .der, .zip, folder)'),
    click.option('--reader', is_flag=True, help='Read a card through a PC/SC reader (same as --interface pcsc)'),
    click.option('--reader-name', help='PC/SC reader name, or any part of it'),
    click.option('--interface', 'interface', type=click.Choice(list(svc.INTERFACES)),
                 help='Read a card through this interface'),
    click.option('--opt', 'opts', multiple=True, metavar='NAME=VALUE',
                 help='Interface setting, repeatable (for example --opt port=COM5 --opt at_mode=crsm)'),
    click.option('--pin', default=None, help='Optional PIN1 (4–8 digits) for VERIFY. Never printed or stored.'),
    click.option('--pin2', default=None, help='Optional PIN2 (4–8 digits) for VERIFY. Never printed or stored.'),
    click.option('--adm', default=None,
                 help='Optional ADM key (16 hex digits or 4–8 digits) for VERIFY. Never printed or stored.'),
    click.option('--adm-ref', default='0x0A', show_default=True,
                 help='ADM VERIFY key reference: 0x0A..0x0E'),
    click.option('--depth', type=click.Choice(list(svc.SCAN_DEPTHS)), default='catalog', show_default=True,
                 help='catalog: known files. full: probe every file ID.'),
    click.option('--no-euicc', is_flag=True, help='Skip the eUICC (ISD-R) information reads'),
    click.option('--pysim-path', help='Folder that contains pySim (for SAIP package decoding)'),
]


def source_options(func):
    for option in reversed(_source_options):
        func = option(func)
    return func


def _load_profile(input_path, reader, reader_name, interface, opts, pin, depth, no_euicc, pysim_path,
                  pin2=None, adm=None, adm_ref='0x0A'):
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    if reader and not interface:
        interface = 'pcsc'
    if interface:
        options = dict(item.split('=', 1) for item in opts if '=' in item)
        if reader_name:
            options['reader'] = reader_name
        if interface == 'simulated' and input_path and 'source' not in options:
            options['source'] = input_path
        click.echo(f'Reading the card through {svc.INTERFACES[interface]} ({svc.SCAN_DEPTHS[depth]})...')
        profile = svc.scan(interface, options, pin=pin, pin2=pin2, adm=adm, adm_ref=adm_ref,
                           depth=depth, include_euicc=not no_euicc, progress=lambda message: None)
    elif input_path:
        click.echo(f'Reading {input_path}...')
        profile = svc.load_file(input_path)
    else:
        raise click.UsageError('Give --input, --reader or --interface.')
    for error in profile.errors:
        click.echo(f'  ! {error}', err=True)
    if not profile.files and not profile.applications:
        click.echo('No profile data could be read.', err=True)
        sys.exit(3)
    present = sum(1 for record in profile.file_records if record.get('read_status') != 'missing')
    click.echo(f'Read {present} files and {len(profile.applications)} applications.')
    return profile


def _print_result(diff, limit=40):
    click.echo('')
    click.echo('=' * 72)
    click.echo(f'VERDICT: {diff.verdict}')
    click.echo(VERDICT_TEXT[diff.verdict])
    click.echo(f'Baseline: {diff.baseline_label}')
    for reason in diff.reasons:
        click.echo(f'  - {reason}')
    counts = diff.counts()
    click.echo('Marks: ' + '  '.join(f'{mark} {count}' for mark, count in counts.items() if count))
    if diff.variant_fit:
        click.echo('Baseline fit:')
        for item in diff.variant_fit:
            click.echo(f"  {'*' if item['best'] else ' '} {item['baseline']}: {item['differences']} difference(s)")
    click.echo('Critical files:')
    for row in critical_rows(diff):
        click.echo(f"  {row.mark} {row.key:<16} {row.status:<20} {'; '.join(row.details)[:90]}")
    differences = diff.differences()
    if differences:
        click.echo(f'Differences ({len(differences)}):')
        for row in differences[:limit]:
            click.echo(f"  {row.mark} {row.key:<24} {'; '.join(row.details)[:100]}")
        if len(differences) > limit:
            click.echo(f'  ... and {len(differences) - limit} more (see the report)')
    for note in diff.notes:
        click.echo(f'Note: {note}')
    click.echo('=' * 72)


def _export(profile, diff, outputs, differences_only=False):
    report = svc.make_report(profile, diff, differences_only=differences_only)
    for output in outputs:
        try:
            for path in svc.export_report(report, output):
                click.echo(f'Saved {path}')
        except SecretLeakError as exc:
            click.echo(f'! {exc}', err=True)
            sys.exit(3)


@cli.command()
@source_options
@click.option('--baseline', type=click.Choice(['ts48', 'file']), default='ts48', show_default=True,
              help='Compare with TS.48 v7 or with another file')
@click.option('--variant', default='auto', show_default=True,
              help='TS.48 variant: auto, summary, BER-TLV-RAM, BER-TLV-NoRAM, NoBER-TLV-RAM, NoBER-TLV-NoRAM')
@click.option('--baseline-file', help='Baseline package, dump or saved scan (with --baseline file)')
@click.option('--member', help='Package inside a zip baseline to use instead of the best fit')
@click.option('--output', '-o', 'outputs', multiple=True,
              help='Report file, repeatable. Format from the suffix: .md .json .xlsx .csv .docx .pptx')
@click.option('--differences-only', is_flag=True,
              help='Export comparison tables with ≠ / − / + (and secret mismatches) only')
@click.option('--no-summary', is_flag=True, help='Do not print the result')
def validate(input_path, reader, reader_name, interface, opts, pin, pin2, adm, adm_ref, depth, no_euicc,
             pysim_path, baseline, variant, baseline_file, member, outputs, differences_only, no_summary):
    """Read a profile and compare it with TS.48 v7 or another baseline.

    Exit code: 0 match, 1 differs, 2 incomplete evidence, 3 error.
    """
    try:
        profile = _load_profile(input_path, reader, reader_name, interface, opts, pin, depth, no_euicc, pysim_path,
                                pin2=pin2, adm=adm, adm_ref=adm_ref)
        if baseline == 'file' and not baseline_file:
            raise click.UsageError('--baseline file needs --baseline-file')
        diff = svc.run_compare(profile, baseline, variant=variant, path=baseline_file, member=member)
        if not no_summary:
            _print_result(diff)
        _export(profile, diff, outputs, differences_only=differences_only)
        sys.exit(EXIT_CODES[diff.verdict])
    except click.UsageError:
        raise
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(3)


@cli.command()
@click.argument('baseline_path')
@click.argument('profile_path')
@click.option('--output', '-o', 'outputs', multiple=True, help='Report file, repeatable (.md .json .xlsx .csv .docx .pptx)')
@click.option('--differences-only', is_flag=True,
              help='Export comparison tables with ≠ / − / + (and secret mismatches) only')
@click.option('--pysim-path', help='Folder that contains pySim (for SAIP package decoding)')
def compare(baseline_path, profile_path, outputs, differences_only, pysim_path):
    """Compare two files directly: BASELINE_PATH is the expected side, PROFILE_PATH the checked side."""
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    profile = svc.load_file(profile_path)
    for error in profile.errors:
        click.echo(f'  ! {error}', err=True)
    diff = svc.run_compare(profile, 'file', path=baseline_path)
    _print_result(diff)
    _export(profile, diff, outputs, differences_only=differences_only)
    sys.exit(EXIT_CODES[diff.verdict])


@cli.command()
@source_options
@click.option('--output', '-o', 'outputs', multiple=True, required=True,
              help='Inventory file, repeatable. Save as .json to re-import it later as a dump or baseline.')
def scan(input_path, reader, reader_name, interface, opts, pin, pin2, adm, adm_ref, depth, no_euicc,
         pysim_path, outputs):
    """Read every file and the eUICC information without comparing."""
    profile = _load_profile(input_path, reader, reader_name, interface, opts, pin, depth, no_euicc, pysim_path,
                            pin2=pin2, adm=adm, adm_ref=adm_ref)
    if profile.euicc:
        for field, value in euicc_rows(profile.euicc):
            click.echo(f'  {field}: {value}')
    _export(profile, None, outputs)


@cli.command('save-scan')
@source_options
@click.option('--output', '-o', 'output_path', required=True, help='Scan JSON path (reusable as dump or baseline)')
def save_scan_cmd(input_path, reader, reader_name, interface, opts, pin, pin2, adm, adm_ref, depth, no_euicc,
                  pysim_path, output_path):
    """Save a profile as scan JSON (secrets as digests only). Prefer this over a full report when the file will be a baseline."""
    try:
        profile = _load_profile(input_path, reader, reader_name, interface, opts, pin, depth, no_euicc, pysim_path,
                                pin2=pin2, adm=adm, adm_ref=adm_ref)
        path = svc.save_scan(profile, output_path)
        click.echo(f'Saved scan {path}')
    except SecretLeakError as exc:
        click.echo(f'! {exc}', err=True)
        sys.exit(3)
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(3)


@cli.command('batch-validate')
@click.argument('inputs', nargs=-1, required=True)
@click.option('--baseline', type=click.Choice(['ts48', 'file']), default='ts48', show_default=True)
@click.option('--variant', default='auto', show_default=True, help='TS.48 variant when --baseline ts48')
@click.option('--baseline-file', help='Baseline package, dump or saved scan (with --baseline file)')
@click.option('--member', help='Package inside a zip baseline to use instead of the best fit')
@click.option('--out-dir', 'out_dir', required=True, type=click.Path(),
              help='Folder for per-item reports plus summary.md and summary.json')
@click.option('--format', 'formats', multiple=True, default=('md', 'json'), show_default=True,
              help='Report format, repeatable (md json xlsx csv docx pptx)')
@click.option('--differences-only', is_flag=True,
              help='Per-item reports keep only ≠ / − / + rows (summary still lists every file)')
@click.option('--pysim-path', help='Folder that contains pySim (for SAIP package decoding)')
def batch_validate_cmd(inputs, baseline, variant, baseline_file, member, out_dir, formats,
                       differences_only, pysim_path):
    """Validate many dumps/packages against one baseline and write a batch summary.

    INPUTS may be files, directories of dumps/packages, or globs.

    Exit code: 0 all MATCH, 1 any DIFFERS, 2 any INCOMPLETE EVIDENCE (and no DIFFERS),
    3 every item failed or a hard error occurred before the run.
    """
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    if baseline == 'file' and not baseline_file:
        raise click.UsageError('--baseline file needs --baseline-file')
    try:
        paths = svc.discover_batch_inputs(inputs)
        summary = svc.batch_validate(
            paths,
            baseline_kind=baseline,
            variant=variant,
            baseline_path=baseline_file,
            member=member,
            out_dir=out_dir,
            formats=formats,
            differences_only=differences_only,
            progress=lambda message: click.echo(message),
        )
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(3)
    click.echo('')
    click.echo(f"Summary: MATCH {summary['match']}  DIFFERS {summary['differs']}  "
               f"INCOMPLETE {summary['incomplete']}  ERROR {summary['error']}")
    click.echo(f"Wrote {summary['summary_md']}")
    click.echo(f"Wrote {summary['summary_json']}")
    if summary['total'] and summary['error'] == summary['total']:
        sys.exit(3)
    worst = summary.get('worst_verdict')
    if worst:
        sys.exit(EXIT_CODES[worst])
    sys.exit(3)


@cli.command('build-reference')
@click.option('--package', 'package_path', required=True, help='Official TS48_v7.0_SAIP2.3 zip, or a folder of .der files')
@click.option('--out', 'out_dir', default=None, help='Output folder (default reference_data/ts48_v7)')
@click.option('--pysim-path', help='Folder that contains pySim')
def build_reference_cmd(package_path, out_dir, pysim_path):
    """Build per-variant TS.48 baselines from the official SAIP packages (needs pySim).

    Secret file content is stored only as a SHA-256 digest; secret profile elements
    (keys, PIN, PUK, ADM) are not extracted at all.
    """
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    try:
        written = build_reference(package_path, out_dir)
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(3)
    for path in written:
        click.echo(f'Saved {path}')


@cli.command()
def interfaces():
    """List the reading interfaces, their settings and the devices found."""
    for kind, label in svc.INTERFACES.items():
        click.echo(f'{kind}: {label}')
        devices = svc.list_devices(kind)
        if devices:
            for device in devices:
                click.echo(f'    device: {device}')
        for option in svc.INTERFACE_OPTIONS[kind]:
            choices = f" [{'/'.join(option['choices'])}]" if option.get('choices') else ''
            click.echo(f"    --opt {option['name']}=...  {option['label']}{choices} (default {option['default'] or 'none'})")
    click.echo('')
    for key, value in svc.environment_status().items():
        click.echo(f'{key}: {value}')


@cli.command('check-setup')
def check_setup_cmd():
    """Summarize whether this PC can read cards, decode packages, and run the sample."""
    report = svc.check_setup()
    env = report['environment']
    click.echo('TS.48 eSIM Profile Inspector — setup check')
    click.echo('=' * 56)
    for key in ('pcsc', 'at', 'ftdi', 'pysim'):
        click.echo(f'{key}: {env[key]}')
    variants = env.get('ts48_variants') or []
    click.echo(f"ts48_variants: {', '.join(variants) if variants else '(none installed)'}")
    click.echo(f"demo sample: {'available' if env.get('demo_scan') else 'missing'}")
    click.echo('')
    if report['pcsc_readers']:
        click.echo('PC/SC readers:')
        for name in report['pcsc_readers']:
            click.echo(f'  • {name}')
    else:
        click.echo('PC/SC readers: none found' + (f' ({report["reader_note"]})' if report['reader_note'] else ''))
    if report['tips']:
        click.echo('')
        click.echo('Next steps:')
        for tip in report['tips']:
            click.echo(f'  • {tip}')
    ready = []
    if report['ok_for_demo']:
        ready.append('demo')
    if report['ok_for_pcsc']:
        ready.append('PC/SC card read')
    click.echo('')
    click.echo('Ready for: ' + (', '.join(ready) if ready else 'install steps above first'))


@cli.command()
@click.option('--baseline', type=click.Choice(['ts48', 'file', 'self']), default='ts48', show_default=True,
              help='ts48: bundled TS.48 summary/variants. self: compare the sample to itself (MATCH).')
@click.option('--variant', default='auto', show_default=True, help='TS.48 variant when --baseline ts48')
@click.option('--output', '-o', 'outputs', multiple=True, help='Report file, repeatable')
@click.option('--no-summary', is_flag=True, help='Do not print the result')
def demo(baseline, variant, outputs, no_summary):
    """Load the bundled sample profile (no hardware) and compare it.

    Use this to learn the marks and reports before connecting a reader.
    """
    try:
        profile = svc.load_demo()
        if baseline == 'self':
            diff = svc.run_compare(profile, 'file', path=str(svc.demo_scan_path()))
        else:
            diff = svc.run_compare(profile, 'ts48', variant=variant)
        if not no_summary and diff:
            _print_result(diff)
        _export(profile, diff, outputs)
        if diff:
            sys.exit(EXIT_CODES[diff.verdict])
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(3)


@cli.command()
@click.option('--port', default=48148, show_default=True, help='Local port')
@click.option('--no-browser', is_flag=True, help='Do not open a browser window')
def serve(port, no_browser):
    """Start the browser GUI on this computer only (127.0.0.1)."""
    try:
        from .webapp import run_server
    except ImportError:
        from webapp import run_server
    run_server(port=port, open_browser=not no_browser)

@cli.command('show-reference')
@click.option('--variant',
              help='Show specific variant info')
@click.option('--file',
              help='Show specific file info')
@click.option('--critical-only', is_flag=True,
              help='Show only critical files')
def show_reference(variant, file, critical_only):
    """
    Display TS.48 v7 reference information.
    
    Example:
        ts48-validator show-reference --critical-only
    """
    try:
        reference = load_reference()
        
        click.echo("="*70)
        click.echo("TS.48 v7 Reference Data")
        click.echo("="*70)
        click.echo(f"\nVersion: {reference.version}")
        click.echo(f"Variants: {', '.join(reference.variants)}")
        
        if variant:
            # Show specific variant
            variant_info = reference.get_variant_info(variant)
            if variant_info:
                click.echo(f"\nVariant: {variant}")
                click.echo(f"Description: {variant_info.get('description', 'N/A')}")
                click.echo(f"Features: {', '.join(variant_info.get('features', []))}")
            else:
                click.echo(f"\nVariant '{variant}' not found", err=True)
        
        elif file:
            # Show specific file
            file_spec = reference.get_file_spec(file)
            if file_spec:
                click.echo(f"\nFile: {file}")
                click.echo(f"File ID: {file_spec.get('file_id', 'N/A')}")
                click.echo(f"Type: {file_spec.get('type', 'N/A')}")
                click.echo(f"Structure: {file_spec.get('structure', 'N/A')}")
                
                if file_spec.get('structure') == 'transparent':
                    click.echo(f"Length: {file_spec.get('length', 'N/A')} bytes")
                elif file_spec.get('structure') == 'linear_fixed':
                    click.echo(f"Records: {file_spec.get('num_records', 'N/A')} × "
                              f"{file_spec.get('record_size', 'N/A')} bytes")
                
                click.echo(f"Description: {file_spec.get('description', 'N/A')}")
                
                if reference.is_critical_file(file):
                    click.echo("⚠ CRITICAL FILE")
                
                if reference.is_ff_content_file(file):
                    click.echo("Content: All-FF (present but unassigned)")
                
                if file_spec.get('notes'):
                    click.echo(f"Notes: {file_spec['notes']}")
            else:
                click.echo(f"\nFile '{file}' not found", err=True)
        
        else:
            # Show summary
            click.echo("\nApplications:")
            for app_name, app_spec in reference.applications.items():
                click.echo(f"  • {app_name}")
                click.echo(f"    AID: {app_spec.get('aid', 'N/A')}")
                click.echo(f"    File ID: {app_spec.get('file_id', 'N/A')}")
            
            critical_files = reference.get_critical_files()
            click.echo(f"\nCritical Files ({len(critical_files)}):")
            for file_name in critical_files:
                file_spec = reference.get_file_spec(file_name)
                if file_spec:
                    click.echo(f"  • {file_name} ({file_spec.get('file_id', 'N/A')}): "
                              f"{file_spec.get('description', 'N/A')}")
            
            if not critical_only:
                all_files = reference.list_all_files()
                other_files = [f for f in all_files if f not in critical_files and not f.startswith('ADF_')]
                
                if other_files:
                    click.echo(f"\nOther Files ({len(other_files)}):")
                    for file_name in sorted(other_files)[:20]:  # Show first 20
                        file_spec = reference.get_file_spec(file_name)
                        if file_spec:
                            click.echo(f"  • {file_name} ({file_spec.get('file_id', 'N/A')})")
                    
                    if len(other_files) > 20:
                        click.echo(f"  ... and {len(other_files) - 20} more")
            
            # Common confusions
            confusions = reference.get_common_confusions()
            if confusions:
                click.echo("\nCommon Confusion Points:")
                for confusion in confusions:
                    if 'file' in confusion:
                        click.echo(f"  ⚠ {confusion['file']} ({confusion['file_id']}): {confusion['note']}")
                    else:
                        click.echo(f"  ⚠ {confusion['concept']}: {confusion['note']}")
        
        click.echo("\n" + "="*70 + "\n")
        
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@cli.command('inspect')
@click.option('--input', '-i', 'input_path', required=True, help='Dump, saved scan, or SAIP package')
@click.option('--file', 'file_key', default=None, help='Show one file by path or file ID (redacted)')
@click.option('--json', 'as_json', is_flag=True, help='Print JSON instead of text')
@click.option('--pysim-path', help='Folder that contains pySim (for SAIP package decoding)')
def inspect_cmd(input_path, file_key, as_json, pysim_path):
    """Summarize a profile: file counts, apps, critical TS.48 files, eUICC."""
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    try:
        profile = svc.load_file(input_path)
        summary = svc.inspect_profile(profile)
        if file_key:
            detail = svc.file_detail(profile, file_key)
            if detail is None:
                raise click.ClickException(f'No file matched {file_key!r}')
            summary['file'] = {key: value for key, value in detail.items() if key != 'content'}
        if as_json:
            click.echo(json.dumps(summary, indent=2, default=str))
            return
        click.echo(f"Source: {summary['source']} ({summary['source_type']})")
        click.echo(f"Complete: {summary['complete']}  Files: {summary['file_count']}  "
                   f"Statuses: {summary['status_counts']}")
        if summary['applications']:
            click.echo('Applications:')
            for app in summary['applications']:
                click.echo(f"  • {app['name']}: AID={app.get('aid') or '—'}  "
                           f"EF_DIR={app.get('in_ef_dir')}  channel={app.get('channel')}")
        click.echo('Critical TS.48 files:')
        for item in summary['critical']:
            mark = '✓' if item['present'] else '−'
            click.echo(f"  {mark} {item['name']} ({item['key']})  {item['status']}")
        if summary['euicc']:
            click.echo('eUICC:')
            for field, value in summary['euicc']:
                click.echo(f'  {field}: {value}')
        if summary.get('file'):
            click.echo(f"\nFile {file_key}:")
            for key, value in summary['file'].items():
                if value in (None, '', []):
                    continue
                click.echo(f'  {key}: {value}')
        for error in summary['errors']:
            click.echo(f'  ! {error}', err=True)
    except click.ClickException:
        raise
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(3)


@cli.command('find')
@click.option('--input', '-i', 'input_path', required=True, help='Dump, saved scan, or SAIP package')
@click.argument('query')
@click.option('--limit', default=50, show_default=True, help='Maximum hits')
@click.option('--json', 'as_json', is_flag=True, help='Print JSON instead of text')
@click.option('--pysim-path', help='Folder that contains pySim')
def find_cmd(input_path, query, limit, as_json, pysim_path):
    """Search file path / name / ID inside a dump or package."""
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    try:
        profile = svc.load_file(input_path)
        hits = svc.find_files(profile, query, limit=limit)
        if as_json:
            click.echo(json.dumps(hits, indent=2, default=str))
            return
        if not hits:
            click.echo(f'No files matched {query!r}.')
            return
        click.echo(f'{len(hits)} file(s) matching {query!r}:')
        for row in hits:
            click.echo(f"  {row.get('Path')}  {row.get('Name') or ''}  "
                       f"{row.get('Structure') or ''}  {row.get('Status') or ''}")
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(3)


@cli.command('self-test')
@click.option('--json', 'as_json', is_flag=True, help='Print JSON instead of text')
def self_test_cmd(as_json):
    """Run offline self-tests (reference, manual, compare, redaction, find)."""
    report = svc.run_self_tests()
    if as_json:
        click.echo(json.dumps(report, indent=2, default=str))
    else:
        click.echo(f"Self-test: {report['passed']}/{report['total']} passed")
        for item in report['results']:
            mark = '✓' if item['ok'] else '✗'
            click.echo(f"  {mark} {item['name']}: {item['detail']}")
    sys.exit(0 if report['ok'] else 1)


@cli.command('readers')
def readers_cmd():
    """List PC/SC smart card readers visible to this PC."""
    try:
        from .card_reader import list_pcsc_readers
    except ImportError:
        from card_reader import list_pcsc_readers

    names = list_pcsc_readers()
    if not names:
        try:
            import smartcard  # noqa: F401
            click.echo("No PC/SC readers found. Connect the reader; on Windows the Smart Card service must be running.")
        except ImportError:
            click.echo("No PC/SC readers found: pyscard is not installed (pip install 'ts48-esim-inspector[pcsc]' or pyscard).")
        # Empty inventory is not a hard failure for scripts/CI; exit 0 with a clear message.
        return
    click.echo("PC/SC readers:")
    for name in names:
        click.echo(f"  • {name}")


@cli.command('check-reference')
def check_reference():
    """
    Validate reference data self-consistency.
    
    Example:
        ts48-validator check-reference
    """
    try:
        click.echo("Checking TS.48 v7 reference data self-consistency...")
        
        issues = validate_reference_self_consistency()
        
        if not issues:
            click.echo("✓ Reference data is self-consistent")
            sys.exit(0)
        else:
            click.echo(f"\n⚠ Found {len(issues)} consistency issues:\n", err=True)
            for issue in issues:
                click.echo(f"  ! {issue}", err=True)
            sys.exit(1)
            
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


def _print_patch_summary(results):
    summary = svc.summarize_patch_results(results)
    for item in results:
        if item.get('ok'):
            click.echo(f"  ok  {item.get('key')}")
        else:
            click.echo(f"  !   {item.get('key')}: {item.get('error')}", err=True)
    click.echo(f"Patch summary: {summary['ok']} ok, {summary['failed']} failed")
    if summary['failed_keys']:
        click.echo('Failed keys: ' + ', '.join(str(key) for key in summary['failed_keys']))
    return summary


def _collect_batch_paths(source: Path, pattern: str, recursive: bool):
    matcher = source.rglob if recursive else source.glob
    return sorted(path for path in matcher(pattern) if path.is_file())


@cli.command('edit')
@click.option('--input', '-i', 'input_path', required=True,
              help='Profile dump/package/saved scan to edit (output is always JSON)')
@click.option('--output', '-o', 'output_path', required=True, help='Output JSON profile path')
@click.option('--key', help='Canonical file path to edit (e.g. ADF.USIM/6F3E)')
@click.option('--hex', 'content_hex', help='New content as hex (transparent files)')
@click.option('--records', 'records_text', help='Record hex values separated by commas or newlines')
@click.option('--patch', 'patch_path', type=click.Path(exists=True), help='Patch JSON with an edits list')
@click.option('--dry-run', is_flag=True, help='Validate edits without writing --output')
@click.option('--pysim-path', help='Folder that contains pySim (for SAIP package decoding)')
def edit_cmd(input_path, output_path, key, content_hex, records_text, patch_path, dry_run, pysim_path):
    """Edit file content offline and save a JSON profile. Does not write to a card."""
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    if bool(patch_path) == bool(key):
        raise click.UsageError('Give either --patch or --key (with --hex and/or --records).')
    try:
        profile = svc.load_file(input_path)
        if patch_path:
            results = svc.apply_patch(profile, svc.load_patch(patch_path))
            summary = _print_patch_summary(results)
            if summary['failed']:
                click.echo(f"{summary['failed']} edit(s) failed; output not written.", err=True)
                sys.exit(1)
        else:
            records = None
            if records_text:
                records = [part.strip() for part in records_text.replace('\n', ',').split(',') if part.strip()]
            ok, message = svc.validate_file_content(
                profile, key, content_hex=content_hex, records_hex=records)
            if not ok:
                click.echo(f'Error: {message}', err=True)
                sys.exit(1)
            svc.set_file_content(profile, key, content_hex=content_hex, records_hex=records)
            click.echo(f'Updated {key} ({message})')
        if dry_run:
            click.echo('Dry run: no output written')
            return
        written = svc.save_profile_json(profile, output_path)
        click.echo(f'Saved {written} (JSON only; not written to a card)')
    except Exception as exc:
        click.echo(f'Error: {exc}', err=True)
        sys.exit(1)


@cli.command('edit-batch')
@click.option('--dir', 'input_dir', required=True, type=click.Path(exists=True, file_okay=False),
              help='Folder of profile JSON files')
@click.option('--glob', 'pattern', default='*.json', show_default=True, help='Filename glob inside --dir')
@click.option('--patch', 'patch_path', required=True, type=click.Path(exists=True),
              help='Patch JSON applied to each profile')
@click.option('--out-dir', required=True, type=click.Path(file_okay=False),
              help='Output folder (inputs are never overwritten)')
@click.option('--recursive', '-r', is_flag=True, help='Match --glob under subfolders of --dir')
@click.option('--dry-run', is_flag=True, help='Validate patches without writing under --out-dir')
@click.option('--pysim-path', help='Folder that contains pySim (for SAIP package decoding)')
def edit_batch_cmd(input_dir, pattern, patch_path, out_dir, recursive, dry_run, pysim_path):
    """Apply one patch JSON to many profile files. Writes only under --out-dir."""
    if pysim_path:
        svc.set_pysim_path(pysim_path)
    patch = svc.load_patch(patch_path)
    source = Path(input_dir)
    target = Path(out_dir)
    if not dry_run:
        target.mkdir(parents=True, exist_ok=True)
    paths = _collect_batch_paths(source, pattern, recursive)
    if not paths:
        click.echo(f'No files matched {pattern} in {input_dir}', err=True)
        sys.exit(1)
    ok_count = failed_count = 0
    total = len(paths)
    click.echo(f'Applying patch to {total} profile(s)' + (' [dry-run]' if dry_run else ''))
    for index, path in enumerate(paths, start=1):
        label = str(path.relative_to(source)) if recursive else path.name
        prefix = f'[{index}/{total}]'
        try:
            profile = svc.load_file(str(path))
            results = svc.apply_patch(profile, patch)
            summary = svc.summarize_patch_results(results)
            if summary['failed']:
                failed_count += 1
                detail = '; '.join(
                    f"{item.get('key')}: {item.get('error')}" for item in summary['errors'][:3])
                more = '' if summary['failed'] <= 3 else f' (+{summary["failed"] - 3} more)'
                click.echo(f'{prefix} FAIL {label}: {detail}{more}', err=True)
                continue
            if dry_run:
                ok_count += 1
                click.echo(f'{prefix} OK   {label} ({summary["ok"]} edit(s), dry-run)')
                continue
            out_path = target / path.relative_to(source) if recursive else target / path.name
            out_path.parent.mkdir(parents=True, exist_ok=True)
            svc.save_profile_json(profile, str(out_path))
            ok_count += 1
            click.echo(f'{prefix} OK   {label} -> {out_path} ({summary["ok"]} edit(s))')
        except Exception as exc:
            failed_count += 1
            click.echo(f'{prefix} FAIL {label}: {exc}', err=True)
    click.echo(f'Done: {ok_count} ok, {failed_count} failed' + (' (dry-run)' if dry_run else ''))
    if failed_count:
        sys.exit(1)


def main():
    """Entry point for CLI."""
    _utf8_console()
    cli()


if __name__ == '__main__':
    main()
