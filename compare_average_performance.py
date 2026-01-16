#!/usr/bin/env python3
"""
Average Performance Comparison Script for Rally OpenStack Results

This script compares average time results across multiple Rally runs from
pre-eventlet and post-eventlet directories to determine if there are any
performance regressions.

Optimized for memory efficiency by processing files incrementally.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List


class AveragePerformanceComparator:
    def __init__(self, pre_eventlet_dir: str, post_eventlet_dir: str):
        self.pre_eventlet_dir = pre_eventlet_dir
        self.post_eventlet_dir = post_eventlet_dir
        self.pre_eventlet_files = []
        self.post_eventlet_files = []
        
    def get_json_file_paths(self, directory: str) -> List[Path]:
        """Get paths to all JSON files in a directory without loading them."""
        dir_path = Path(directory)
        
        if not dir_path.exists():
            print(f"✗ Error: Directory '{directory}' not found")
            return []
        
        json_file_paths = sorted(dir_path.glob("*.json"))
        
        if not json_file_paths:
            print(f"⚠ Warning: No JSON files found in '{directory}'")
            return []
        
        return json_file_paths
    
    def load_data(self):
        """Get file paths from both directories."""
        print(f"Scanning pre-eventlet results from: {self.pre_eventlet_dir}")
        self.pre_eventlet_files = self.get_json_file_paths(self.pre_eventlet_dir)
        print(f"  Found {len(self.pre_eventlet_files)} files\n")
        
        print(f"Scanning post-eventlet results from: {self.post_eventlet_dir}")
        self.post_eventlet_files = self.get_json_file_paths(self.post_eventlet_dir)
        print(f"  Found {len(self.post_eventlet_files)} files\n")
        
        if not self.pre_eventlet_files:
            print("✗ Error: No pre-eventlet files found")
            sys.exit(1)
        
        if not self.post_eventlet_files:
            print("✗ Error: No post-eventlet files found")
            sys.exit(1)
    
    def extract_workload_metrics_from_file(self, filepath: Path, verbose: bool = False) -> Dict[str, dict]:
        """Extract only essential workload metrics from a JSON file."""
        workload_metrics = {}
        
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            # Only extract what we need
            task_count = 0
            subtask_count = 0
            workload_count = 0
            
            for task in data.get('tasks', []):
                task_count += 1
                for subtask in task.get('subtasks', []):
                    subtask_count += 1
                    subtask_title = subtask.get('title', 'Unknown')
                    if not subtask_title:
                        subtask_title = '(empty title)'
                    
                    for workload in subtask.get('workloads', []):
                        workload_count += 1
                        scenario = workload.get('scenario', {})
                        scenario_name = list(scenario.keys())[0] if scenario else 'Unknown'
                        
                        # Create a unique key for this workload
                        key = f"{subtask_title} :: {scenario_name}"
                        
                        # Only store the metrics we need
                        workload_metrics[key] = {
                            'min_duration': workload.get('min_duration', 0),
                            'max_duration': workload.get('max_duration', 0),
                            'load_duration': workload.get('load_duration', 0),
                            'full_duration': workload.get('full_duration', 0),
                        }
            
            if verbose:
                print(f"    Found {task_count} task(s), {subtask_count} subtask(s), {workload_count} workload(s)")
            
            return workload_metrics
            
        except Exception as e:
            print(f"  ✗ Error processing {filepath.name}: {e}")
            return {}
    
    def calculate_averages(self, file_paths: List[Path]) -> Dict[str, dict]:
        """Calculate average metrics across multiple runs, processing files incrementally."""
        # Accumulate sums and counts instead of storing all values
        metrics_accumulator = defaultdict(lambda: {
            'min_duration_sum': 0,
            'max_duration_sum': 0,
            'load_duration_sum': 0,
            'full_duration_sum': 0,
            'count': 0
        })
        
        # Process each file one at a time to minimize memory usage
        for filepath in file_paths:
            print(f"  Processing {filepath.name}...")
            workload_metrics = self.extract_workload_metrics_from_file(filepath, verbose=True)
            
            # Accumulate metrics
            for key, metrics in workload_metrics.items():
                metrics_accumulator[key]['min_duration_sum'] += metrics['min_duration']
                metrics_accumulator[key]['max_duration_sum'] += metrics['max_duration']
                metrics_accumulator[key]['load_duration_sum'] += metrics['load_duration']
                metrics_accumulator[key]['full_duration_sum'] += metrics['full_duration']
                metrics_accumulator[key]['count'] += 1
            
            # Free memory by not keeping the data
            del workload_metrics
        
        # Calculate averages
        averages = {}
        for key, acc in metrics_accumulator.items():
            count = acc['count']
            if count > 0:
                averages[key] = {
                    'min_duration': acc['min_duration_sum'] / count,
                    'max_duration': acc['max_duration_sum'] / count,
                    'load_duration': acc['load_duration_sum'] / count,
                    'full_duration': acc['full_duration_sum'] / count,
                    'count': count
                }
        
        return averages
    
    def calculate_percentage_change(self, baseline: float, comparison: float) -> float:
        """Calculate percentage change from baseline to comparison."""
        if baseline == 0:
            return 0 if comparison == 0 else float('inf')
        return ((comparison - baseline) / baseline) * 100
    
    def compare_averages(self, threshold_percent: float = 5.0):
        """Compare average metrics between pre and post eventlet."""
        print(f"\n{'='*80}")
        print(f"AVERAGE PERFORMANCE COMPARISON REPORT")
        print(f"{'='*80}")
        print(f"Pre-eventlet:  {self.pre_eventlet_dir} ({len(self.pre_eventlet_files)} runs)")
        print(f"Post-eventlet: {self.post_eventlet_dir} ({len(self.post_eventlet_files)} runs)")
        print(f"Threshold:     {threshold_percent}% (changes above this are flagged)")
        print(f"{'='*80}\n")
        
        # Calculate averages
        print("Calculating pre-eventlet averages...")
        pre_averages = self.calculate_averages(self.pre_eventlet_files)
        print(f"✓ Pre-eventlet:  {len(pre_averages)} unique workloads\n")
        
        print("Calculating post-eventlet averages...")
        post_averages = self.calculate_averages(self.post_eventlet_files)
        print(f"✓ Post-eventlet: {len(post_averages)} unique workloads\n")
        
        # Find common workloads
        common_keys = set(pre_averages.keys()) & set(post_averages.keys())
        pre_only = set(pre_averages.keys()) - set(post_averages.keys())
        post_only = set(post_averages.keys()) - set(pre_averages.keys())
        
        if pre_only:
            print(f"⚠ Workloads only in pre-eventlet ({len(pre_only)}):")
            for key in sorted(pre_only):
                print(f"  - {key}")
            print()
        
        if post_only:
            print(f"⚠ Workloads only in post-eventlet ({len(post_only)}):")
            for key in sorted(post_only):
                print(f"  - {key}")
            print()
        
        if not common_keys:
            print("✗ Error: No common workloads found between pre and post eventlet runs")
            sys.exit(1)
        
        print(f"Common workloads to compare ({len(common_keys)}):")
        for i, key in enumerate(sorted(common_keys), 1):
            print(f"  {i}. {key}")
        print()
        
        # Compare common workloads
        print(f"{'='*80}")
        print("DETAILED COMPARISON")
        print(f"{'='*80}\n")
        
        metrics_to_compare = ['min_duration', 'max_duration', 'load_duration', 'full_duration']
        regressions = []
        improvements = []
        neutral = []
        
        for key in sorted(common_keys):
            pre = pre_averages[key]
            post = post_averages[key]
            
            has_regression = False
            has_improvement = False
            changes = []
            
            for metric in metrics_to_compare:
                pre_val = pre[metric]
                post_val = post[metric]
                change_pct = self.calculate_percentage_change(pre_val, post_val)
                
                changes.append({
                    'metric': metric,
                    'pre': pre_val,
                    'post': post_val,
                    'change_pct': change_pct,
                    'diff': post_val - pre_val
                })
                
                if abs(change_pct) > threshold_percent:
                    if change_pct > 0:
                        has_regression = True
                    else:
                        has_improvement = True
            
            # Categorize workload
            workload_info = {
                'workload': key,
                'changes': changes
            }
            
            if has_regression:
                regressions.append(workload_info)
            elif has_improvement:
                improvements.append(workload_info)
            else:
                neutral.append(workload_info)
            
            # Print workload comparison for all workloads
            print(f"Workload: {key}")
            print(f"{'─'*80}")
            
            if has_regression or has_improvement:
                # Show detailed changes for significant differences
                for change in changes:
                    if abs(change['change_pct']) > threshold_percent:
                        status = "🔴 REGRESSION" if change['change_pct'] > 0 else "🟢 IMPROVEMENT"
                        print(f"  {status} - {change['metric']}")
                        print(f"    Pre-eventlet (avg):  {change['pre']:.6f}s")
                        print(f"    Post-eventlet (avg): {change['post']:.6f}s")
                        print(f"    Difference:          {change['diff']:+.6f}s ({change['change_pct']:+.2f}%)")
            else:
                # Show summary for workloads without significant changes
                print(f"  ✓ No significant changes detected (within {threshold_percent}% threshold)")
                # Show most relevant metric (full_duration)
                full_dur_change = next(c for c in changes if c['metric'] == 'full_duration')
                print(f"    full_duration: {full_dur_change['pre']:.6f}s → {full_dur_change['post']:.6f}s ({full_dur_change['change_pct']:+.2f}%)")
            
            print()
        
        return regressions, improvements, neutral
    
    def print_summary(self, regressions: List[dict], improvements: List[dict], neutral: List[dict]):
        """Print a summary of the comparison."""
        print(f"\n{'='*80}")
        print("SUMMARY")
        print(f"{'='*80}\n")
        
        total_workloads = len(regressions) + len(improvements) + len(neutral)
        
        print(f"Total workloads compared: {total_workloads}")
        print(f"  Workloads with regressions:   {len(regressions)}")
        print(f"  Workloads with improvements:  {len(improvements)}")
        print(f"  Workloads with no significant change: {len(neutral)}")
        print()
        
        # Calculate overall performance
        total_regression_count = sum(
            len([c for c in r['changes'] if c['change_pct'] > 5.0]) 
            for r in regressions
        )
        total_improvement_count = sum(
            len([c for c in i['changes'] if c['change_pct'] < -5.0]) 
            for i in improvements
        )
        
        if total_regression_count > 0:
            print(f"🔴 PERFORMANCE REGRESSIONS DETECTED: {total_regression_count} metric(s)")
            print(f"   Affected workloads: {len(regressions)}")
            for regression in regressions:
                print(f"   - {regression['workload']}")
            print()
        
        if total_improvement_count > 0:
            print(f"🟢 PERFORMANCE IMPROVEMENTS: {total_improvement_count} metric(s)")
            print(f"   Affected workloads: {len(improvements)}")
            for improvement in improvements:
                print(f"   - {improvement['workload']}")
            print()
        
        # Determine which version performed better overall
        print(f"{'='*80}")
        print("OVERALL VERDICT")
        print(f"{'='*80}\n")
        
        if total_regression_count > total_improvement_count:
            print("⚠️  POST-EVENTLET VERSION HAS WORSE PERFORMANCE")
            print(f"   Regressions: {total_regression_count} | Improvements: {total_improvement_count}")
            print(f"   Net change: {total_regression_count - total_improvement_count} more regressions")
        elif total_improvement_count > total_regression_count:
            print("✓  POST-EVENTLET VERSION HAS BETTER PERFORMANCE")
            print(f"   Improvements: {total_improvement_count} | Regressions: {total_regression_count}")
            print(f"   Net change: {total_improvement_count - total_regression_count} more improvements")
        else:
            print("~  POST-EVENTLET VERSION HAS SIMILAR PERFORMANCE")
            print(f"   Improvements: {total_improvement_count} | Regressions: {total_regression_count}")
            print("   No significant net performance change")
        
        print(f"\n{'='*80}\n")
        
        # Exit with error code if there are regressions
        if total_regression_count > 0:
            print("⚠ WARNING: Performance regressions detected!")
            print("The post-eventlet changes should not introduce performance regressions.")
            return 1
        else:
            print("✓ SUCCESS: No performance regressions detected!")
            return 0
    
    def run(self, threshold_percent: float = 5.0):
        """Run the complete comparison."""
        self.load_data()
        regressions, improvements, neutral = self.compare_averages(threshold_percent)
        return self.print_summary(regressions, improvements, neutral)


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Compare average Rally OpenStack performance results across multiple runs',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Compare with default directories and threshold (5%)
  %(prog)s
  
  # Compare with custom directories
  %(prog)s --pre-dir runs/pre-eventlet-results --post-dir runs/post-eventlet-results
  
  # Compare with custom threshold (10%)
  %(prog)s -t 10
        """
    )
    parser.add_argument(
        '--pre-dir',
        default='runs/pre-eventlet-results',
        help='Pre-eventlet results directory (default: runs/pre-eventlet-results)'
    )
    parser.add_argument(
        '--post-dir',
        default='runs/post-eventlet-results',
        help='Post-eventlet results directory (default: runs/post-eventlet-results)'
    )
    parser.add_argument(
        '-t', '--threshold',
        type=float,
        default=5.0,
        help='Percentage threshold for flagging changes (default: 5.0)'
    )
    
    args = parser.parse_args()
    
    comparator = AveragePerformanceComparator(args.pre_dir, args.post_dir)
    exit_code = comparator.run(args.threshold)
    sys.exit(exit_code)


if __name__ == '__main__':
    main()

