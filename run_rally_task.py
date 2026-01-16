#!/usr/bin/env python3
"""
Rally Task Runner Script

This script runs Rally tasks multiple times before and after applying eventlet changes,
then compares the performance results.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional


class RallyTaskRunner:
    def __init__(self, iterations: int = 3):
        self.iterations = iterations
        self.uuids = []
        self.pre_eventlet_dir = "runs/pre-eventlet-results"
        self.post_eventlet_dir = "runs/post-eventlet-results"
        
    def setup_directories(self):
        """Create result directories if they don't exist."""
        Path(self.pre_eventlet_dir).mkdir(parents=True, exist_ok=True)
        Path(self.post_eventlet_dir).mkdir(parents=True, exist_ok=True)
        print(f"✓ Created directories: {self.pre_eventlet_dir}, {self.post_eventlet_dir}")
    
    def extract_uuid_from_output(self, output: str) -> Optional[str]:
        """Extract UUID from rally task output."""
        # Pattern: rally task report 7d54b2b8-9fb8-4b17-aac8-79bbf113667d --json --out output.json
        pattern = r'rally task report ([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'
        match = re.search(pattern, output)
        return match.group(1) if match else None
    
    def run_rally_task(self, results_dir: str):
        """Run rally task multiple times and save results."""
        print("\n" + "=" * 80)
        print(f"Running Rally task {self.iterations} times in {results_dir}")
        print("=" * 80 + "\n")
        
        for i in range(1, self.iterations + 1):
            print("-" * 80)
            print(f"Iteration {i} of {self.iterations} in {results_dir}")
            print("-" * 80)
            
            # Run rally task
            print("Starting Rally task...")
            try:
                # Run the command and capture output in real-time
                process = subprocess.Popen(
                    ['rally', 'task', 'start', 'rally-jobs/manila-no-ss.yaml'],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    universal_newlines=True,
                    bufsize=1
                )
                
                # Stream output line by line to reduce memory usage
                output_lines = []
                for line in process.stdout:
                    print(line, end='')  # Print to console in real-time
                    output_lines.append(line)
                
                process.wait()
                output = ''.join(output_lines)
                
                if process.returncode != 0:
                    print(f"✗ Error: Rally task failed with exit code {process.returncode}")
                    sys.exit(1)
                
            except FileNotFoundError:
                print("✗ Error: 'rally' command not found. Is Rally installed?")
                sys.exit(1)
            except Exception as e:
                print(f"✗ Error running rally task: {e}")
                sys.exit(1)
            
            # Extract UUID
            uuid = self.extract_uuid_from_output(output)
            
            if not uuid:
                print(f"✗ Error: Could not extract UUID from rally task output (iteration {i})")
                sys.exit(1)
            
            print(f"\nExtracted UUID: {uuid}")
            self.uuids.append(uuid)
            
            # Generate JSON report
            print(f"Generating JSON report for iteration {i}...")
            output_file = f"{results_dir}/run-{i}.json"
            
            try:
                result = subprocess.run(
                    ['rally', 'task', 'report', uuid, '--json', '--out', output_file],
                    capture_output=True,
                    text=True,
                    check=True
                )
                print(f"✓ Successfully generated {output_file}\n")
            except subprocess.CalledProcessError as e:
                print(f"✗ Failed to generate {output_file}")
                print(f"Error: {e.stderr}")
                sys.exit(1)
    
    def apply_eventlet_changes(self):
        """Apply eventlet changes from gerrit and restart services."""
        print("\n" + "=" * 80)
        print("Applying eventlet changes")
        print("=" * 80 + "\n")
        
        # Change to manila directory and fetch the change
        manila_dir = os.path.expanduser("~/manila/")
        print(f"Fetching changes in {manila_dir}...")
        
        try:
            # Fetch and cherry-pick the change
            subprocess.run(
                ['git', 'fetch', 'https://review.opendev.org/openstack/manila', 
                 'refs/changes/72/972972/4'],
                cwd=manila_dir,
                check=True
            )
            print("✓ Fetched changes from gerrit")
            
            subprocess.run(
                ['git', 'cherry-pick', 'FETCH_HEAD'],
                cwd=manila_dir,
                check=True
            )
            print("✓ Cherry-picked changes")
            
        except subprocess.CalledProcessError as e:
            print(f"✗ Error applying git changes: {e}")
            sys.exit(1)
        
        # Restart devstack Manila services
        print("\nRestarting Manila services...")
        try:
            subprocess.run(
                'sudo systemctl restart devstack@m-*',
                check=True,
                shell=True
            )
            print("✓ Restarted devstack@m-* services")
        except subprocess.CalledProcessError as e:
            print(f"✗ Error restarting services: {e}")
            sys.exit(1)
        
        # Wait for services to stabilize
        print("\nWaiting 120 seconds for services to stabilize...")
        for remaining in range(120, 0, -10):
            print(f"  {remaining} seconds remaining...", end='\r')
            time.sleep(10)
        print("✓ Wait complete" + " " * 30)
    
    def print_summary(self):
        """Print summary of completed runs."""
        print("\n" + "=" * 80)
        print(f"All {self.iterations} iterations completed!")
        print("=" * 80 + "\n")
        
        print("Generated files:")
        uuid_idx = 0
        for i in range(1, self.iterations + 1):
            if uuid_idx < len(self.uuids):
                print(f"  - {self.pre_eventlet_dir}/run-{i}.json (UUID: {self.uuids[uuid_idx]})")
                uuid_idx += 1
        
        for i in range(1, self.iterations + 1):
            if uuid_idx < len(self.uuids):
                print(f"  - {self.post_eventlet_dir}/run-{i}.json (UUID: {self.uuids[uuid_idx]})")
                uuid_idx += 1
        
        print("\nYou can now compare the results using the performance comparison script.")
    
    def run_comparison(self):
        """Run the performance comparison script."""
        print("\n" + "=" * 80)
        print("Running performance comparison")
        print("=" * 80 + "\n")
        
        comparison_script = Path(__file__).parent / "compare_average_performance.py"
        
        if not comparison_script.exists():
            print(f"⚠ Warning: Comparison script not found at {comparison_script}")
            print("Skipping performance comparison.")
            return
        
        try:
            subprocess.run(
                ['python3', str(comparison_script), 
                 '--pre-dir', self.pre_eventlet_dir,
                 '--post-dir', self.post_eventlet_dir],
                check=False  # Don't fail if comparison fails
            )
        except Exception as e:
            print(f"⚠ Warning: Error running comparison script: {e}")
    
    def run(self):
        """Run the complete workflow."""
        print("\n" + "=" * 80)
        print("Rally OpenStack Performance Testing")
        print("=" * 80 + "\n")
        
        # Setup
        self.setup_directories()
        
        # Pre-eventlet runs
        print("\n📊 Phase 1: Pre-eventlet performance testing")
        self.run_rally_task(self.pre_eventlet_dir)
        
        # Apply changes
        print("\n🔧 Phase 2: Applying eventlet changes")
        self.apply_eventlet_changes()
        
        # Post-eventlet runs
        print("\n📊 Phase 3: Post-eventlet performance testing")
        self.run_rally_task(self.post_eventlet_dir)
        
        # Summary
        self.print_summary()
        
        # Run comparison
        self.run_comparison()


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Run Rally tasks before and after eventlet changes',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run with default settings (3 iterations)
  %(prog)s
  
  # Run with custom number of iterations
  %(prog)s -i 5
  
  # Run with custom number of iterations
  %(prog)s --iterations 10
        """
    )
    parser.add_argument(
        '-i', '--iterations',
        type=int,
        default=3,
        help='Number of iterations to run (default: 3)'
    )
    
    args = parser.parse_args()
    
    if args.iterations < 1:
        print("✗ Error: Iterations must be at least 1")
        sys.exit(1)
    
    runner = RallyTaskRunner(iterations=args.iterations)
    runner.run()


if __name__ == '__main__':
    main()

