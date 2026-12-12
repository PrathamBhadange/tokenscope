"""Web dashboard command for TokenScope."""

import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from tokenscope.cli.state import get_config

# Optional import - web module is excluded from CLI-only package
try:
    from tokenscope.web.app import create_app
    WEB_AVAILABLE = True
except ImportError:
    WEB_AVAILABLE = False
    create_app = None  # type: ignore

app = typer.Typer(help="Start the TokenScope web dashboard")
console = Console()


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", "-h", help="Host to bind to"),
    port: int = typer.Option(8000, "--port", "-p", help="Port to bind to"),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload for development"),
    frontend: bool = typer.Option(True, "--frontend/--no-frontend", help="Serve frontend static files"),
    workers: int = typer.Option(1, "--workers", "-w", help="Number of worker processes"),
):
    """Start the TokenScope web dashboard server."""
    if not WEB_AVAILABLE:
        console.print("[red]Web dashboard not available in this installation.[/red]")
        console.print("Install with: pip install 'tokenscope[web]'")
        sys.exit(1)
    
    config = get_config()
    
    # Configure storage path from config
    db_path = config.config.storage.path
    
    console.print(f"[bold green]Starting TokenScope Web Dashboard[/bold green]")
    console.print(f"Host: {host}")
    console.print(f"Port: {port}")
    console.print(f"Database: {db_path}")
    console.print(f"Frontend: {'Enabled' if frontend else 'Disabled'}")
    console.print(f"Reload: {'Enabled' if reload else 'Disabled'}")
    
    try:
        import uvicorn
        
        # Create the FastAPI app
        app_instance = create_app()
        
        # Run the server
        uvicorn.run(
            app_instance,
            host=host,
            port=port,
            reload=reload,
            workers=workers if not reload else 1,
            log_level="info",
        )
    except ImportError:
        console.print("[red]Error: uvicorn not installed. Install with: pip install uvicorn[/red]")
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Server stopped[/yellow]")


@app.command()
def build(
    frontend_dir: Optional[Path] = typer.Option(None, "--frontend-dir", help="Frontend directory path"),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Output directory for built files"),
):
    """Build the React frontend for production."""
    # Determine frontend directory
    if frontend_dir is None:
        # Try to find frontend directory relative to package
        package_root = Path(__file__).parent.parent.parent.parent
        frontend_dir = package_root / "frontend"
    
    if not frontend_dir.exists():
        console.print(f"[red]Frontend directory not found: {frontend_dir}[/red]")
        console.print("Make sure you're running from the project root or specify --frontend-dir")
        sys.exit(1)
    
    console.print(f"[bold]Building frontend from {frontend_dir}[/bold]")
    
    # Check for package.json
    package_json = frontend_dir / "package.json"
    if not package_json.exists():
        console.print(f"[red]package.json not found in {frontend_dir}[/red]")
        sys.exit(1)
    
    # Install dependencies
    console.print("Installing dependencies...")
    result = subprocess.run(["npm", "ci"], cwd=frontend_dir, capture_output=True, text=True)
    if result.returncode != 0:
        console.print(f"[red]npm ci failed:[/red]\n{result.stderr}")
        sys.exit(1)
    
    # Build
    console.print("Building production bundle...")
    result = subprocess.run(["npm", "run", "build"], cwd=frontend_dir, capture_output=True, text=True)
    if result.returncode != 0:
        console.print(f"[red]npm run build failed:[/red]\n{result.stderr}")
        sys.exit(1)
    
    # Determine output directory
    if output_dir is None:
        output_dir = frontend_dir / "dist"
    
    console.print(f"[green]Build successful! Output: {output_dir}[/green]")
    console.print(f"Files: {len(list(output_dir.rglob('*')))}")


@app.command()
def dev(
    frontend_dir: Optional[Path] = typer.Option(None, "--frontend-dir", help="Frontend directory path"),
):
    """Start the frontend development server (Vite)."""
    if frontend_dir is None:
        package_root = Path(__file__).parent.parent.parent.parent
        frontend_dir = package_root / "frontend"
    
    if not frontend_dir.exists():
        console.print(f"[red]Frontend directory not found: {frontend_dir}[/red]")
        sys.exit(1)
    
    console.print(f"[bold]Starting Vite dev server from {frontend_dir}[/bold]")
    
    try:
        subprocess.run(["npm", "run", "dev"], cwd=frontend_dir, check=True)
    except subprocess.CalledProcessError as e:
        console.print(f"[red]Vite dev server failed: {e}[/red]")
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Dev server stopped[/yellow]")


@app.command()
def install(
    frontend_dir: Optional[Path] = typer.Option(None, "--frontend-dir", help="Frontend directory path"),
):
    """Install frontend dependencies."""
    if frontend_dir is None:
        package_root = Path(__file__).parent.parent.parent.parent
        frontend_dir = package_root / "frontend"
    
    if not frontend_dir.exists():
        console.print(f"[red]Frontend directory not found: {frontend_dir}[/red]")
        sys.exit(1)
    
    console.print(f"[bold]Installing dependencies in {frontend_dir}[/bold]")
    
    try:
        subprocess.run(["npm", "ci"], cwd=frontend_dir, check=True)
        console.print("[green]Dependencies installed successfully![/green]")
    except subprocess.CalledProcessError as e:
        console.print(f"[red]npm ci failed: {e}[/red]")
        sys.exit(1)