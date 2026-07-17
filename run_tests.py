#!/usr/bin/env python3
"""
NeuraChat Test Runner
Executes unit and integration tests with detailed reporting.
"""

import subprocess
import sys
import json
import os
from pathlib import Path
from datetime import datetime

class TestRunner:
    def __init__(self):
        self.project_root = Path(__file__).parent
        self.backend_root = self.project_root / "backend"
        self.results = {
            "timestamp": datetime.now().isoformat(),
            "unit_tests": {"passed": 0, "failed": 0, "skipped": 0, "total": 0, "output": ""},
            "integration_tests": {"passed": 0, "failed": 0, "skipped": 0, "total": 0, "output": ""},
            "coverage": {"percentage": 0, "output": ""},
            "overall_status": "pending"
        }
    
    def run_command(self, cmd, cwd=None, capture=False):
        """Run a command and return status."""
        try:
            if capture:
                result = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=cwd or self.project_root,
                    capture_output=True,
                    text=True,
                    timeout=300
                )
                return result.returncode == 0, result.stdout, result.stderr
            else:
                result = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=cwd or self.project_root,
                    timeout=300
                )
                return result.returncode == 0, "", ""
        except subprocess.TimeoutExpired:
            return False, "", "Command timeout (300s)"
        except Exception as e:
            return False, "", str(e)
    
    def run_unit_tests(self):
        """Run unit tests."""
        print("\n" + "="*80)
        print("UNIT TESTS")
        print("="*80 + "\n")
        
        cmd = "pytest tests/unit/ -v --tb=short --color=yes"
        success, stdout, stderr = self.run_command(cmd, cwd=self.backend_root, capture=True)
        
        output = stdout + stderr
        self.results["unit_tests"]["output"] = output
        
        # Parse pytest output
        if "passed" in output:
            import re
            match = re.search(r'(\d+) passed', output)
            if match:
                self.results["unit_tests"]["passed"] = int(match.group(1))
            
            match = re.search(r'(\d+) failed', output)
            if match:
                self.results["unit_tests"]["failed"] = int(match.group(1))
            
            match = re.search(r'(\d+) skipped', output)
            if match:
                self.results["unit_tests"]["skipped"] = int(match.group(1))
        
        self.results["unit_tests"]["total"] = (
            self.results["unit_tests"]["passed"] +
            self.results["unit_tests"]["failed"] +
            self.results["unit_tests"]["skipped"]
        )
        
        # Print output
        print(output)
        
        return success
    
    def run_integration_tests(self):
        """Run integration tests."""
        print("\n" + "="*80)
        print("INTEGRATION TESTS")
        print("="*80 + "\n")
        
        cmd = "pytest tests/integration/ -v --tb=short --color=yes"
        success, stdout, stderr = self.run_command(cmd, cwd=self.backend_root, capture=True)
        
        output = stdout + stderr
        self.results["integration_tests"]["output"] = output
        
        # Parse pytest output
        if "passed" in output:
            import re
            match = re.search(r'(\d+) passed', output)
            if match:
                self.results["integration_tests"]["passed"] = int(match.group(1))
            
            match = re.search(r'(\d+) failed', output)
            if match:
                self.results["integration_tests"]["failed"] = int(match.group(1))
            
            match = re.search(r'(\d+) skipped', output)
            if match:
                self.results["integration_tests"]["skipped"] = int(match.group(1))
        
        self.results["integration_tests"]["total"] = (
            self.results["integration_tests"]["passed"] +
            self.results["integration_tests"]["failed"] +
            self.results["integration_tests"]["skipped"]
        )
        
        # Print output
        print(output)
        
        return success
    
    def run_coverage(self):
        """Generate coverage report."""
        print("\n" + "="*80)
        print("CODE COVERAGE")
        print("="*80 + "\n")
        
        cmd = "pytest --cov=app --cov-report=term-missing tests/unit/ tests/integration/ -q"
        success, stdout, stderr = self.run_command(cmd, cwd=self.backend_root, capture=True)
        
        output = stdout + stderr
        self.results["coverage"]["output"] = output
        
        # Parse coverage percentage
        import re
        match = re.search(r'TOTAL\s+(\d+)\s+(\d+)\s+(\d+%)', output)
        if match:
            coverage_str = match.group(3)
            self.results["coverage"]["percentage"] = int(coverage_str.rstrip('%'))
        
        # Print output
        print(output)
        
        return success
    
    def print_summary(self):
        """Print test summary."""
        print("\n" + "="*80)
        print("TEST SUMMARY")
        print("="*80 + "\n")
        
        unit = self.results["unit_tests"]
        integration = self.results["integration_tests"]
        coverage = self.results["coverage"]
        
        print(f"Unit Tests:        {unit['passed']}/{unit['total']} passed "
              f"({unit['failed']} failed, {unit['skipped']} skipped)")
        print(f"Integration Tests: {integration['passed']}/{integration['total']} passed "
              f"({integration['failed']} failed, {integration['skipped']} skipped)")
        print(f"Code Coverage:     {coverage['percentage']}%")
        
        total_passed = unit['passed'] + integration['passed']
        total_failed = unit['failed'] + integration['failed']
        
        if total_failed == 0:
            self.results["overall_status"] = "PASS"
            print(f"\n✓ ALL TESTS PASSED ({total_passed} tests)")
        else:
            self.results["overall_status"] = "FAIL"
            print(f"\n✗ {total_failed} TESTS FAILED")
        
        print()
    
    def run_all(self):
        """Run all tests."""
        print("\n" + "="*80)
        print("NeuraChat Test Suite")
        print("="*80)
        
        # Run tests
        unit_ok = self.run_unit_tests()
        integration_ok = self.run_integration_tests()
        coverage_ok = self.run_coverage()
        
        # Summary
        self.print_summary()
        
        # Save results
        results_file = self.backend_root / "test_results.json"
        with open(results_file, 'w') as f:
            json.dump(self.results, f, indent=2)
        
        print(f"Results saved to: {results_file}")
        
        # Return overall status
        return self.results["unit_tests"]["failed"] == 0 and \
               self.results["integration_tests"]["failed"] == 0

def main():
    runner = TestRunner()
    success = runner.run_all()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
