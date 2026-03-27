"""JUnit XML and CSV report generators for CI/CD integration."""

import xml.etree.ElementTree as ET
from xml.dom import minidom
import csv
from pathlib import Path
from typing import Dict, List, Any
from datetime import datetime


class JUnitXMLGenerator:
    """Generates JUnit XML reports for CI/CD systems."""
    
    def __init__(self, output_file: str = "reports/junit.xml"):
        """
        Initialize JUnit XML generator.
        
        Args:
            output_file: Path to output XML file
        """
        self.output_file = Path(output_file)
        self.output_file.parent.mkdir(parents=True, exist_ok=True)
    
    def generate(
        self,
        test_suite_name: str,
        test_results: List[Dict[str, Any]],
        summary: Dict[str, Any]
    ) -> str:
        """
        Generate JUnit XML report.
        
        Args:
            test_suite_name: Name of the test suite
            test_results: List of test result dictionaries
            summary: Summary statistics
        
        Returns:
            Path to generated XML file
        """
        # Create root testsuites element
        testsuites = ET.Element('testsuites')
        testsuites.set('name', test_suite_name)
        testsuites.set('tests', str(summary.get('total_tests', 0)))
        testsuites.set('failures', str(summary.get('failed', 0)))
        testsuites.set('errors', str(summary.get('errors', 0)))
        testsuites.set('skipped', str(summary.get('skipped', 0)))
        testsuites.set('time', str(summary.get('duration', 0.0)))
        testsuites.set('timestamp', datetime.now().isoformat())
        
        # Group results by feature/test case
        grouped_results = self._group_by_test_case(test_results)
        
        for test_case_name, scenarios in grouped_results.items():
            # Create testsuite element for each test case
            testsuite = ET.SubElement(testsuites, 'testsuite')
            testsuite.set('name', test_case_name)
            testsuite.set('tests', str(len(scenarios)))
            
            passed = sum(1 for s in scenarios if s.get('status') == 'passed')
            failed = sum(1 for s in scenarios if s.get('status') == 'failed')
            skipped = sum(1 for s in scenarios if s.get('status') == 'skipped')
            duration = sum(s.get('duration', 0.0) for s in scenarios)
            
            testsuite.set('failures', str(failed))
            testsuite.set('skipped', str(skipped))
            testsuite.set('time', f"{duration:.3f}")
            testsuite.set('timestamp', datetime.now().isoformat())
            
            # Add testcase elements for each scenario
            for scenario in scenarios:
                testcase = ET.SubElement(testsuite, 'testcase')
                testcase.set('name', scenario.get('scenario_name', 'Unknown'))
                testcase.set('classname', test_case_name)
                testcase.set('time', f"{scenario.get('duration', 0.0):.3f}")
                
                # Add test case ID as property
                if 'scenario_id' in scenario:
                    properties = ET.SubElement(testcase, 'properties')
                    prop = ET.SubElement(properties, 'property')
                    prop.set('name', 'test_id')
                    prop.set('value', scenario['scenario_id'])
                
                # Add failure/error/skip elements
                status = scenario.get('status', 'unknown')
                
                if status == 'failed':
                    failure = ET.SubElement(testcase, 'failure')
                    failure.set('message', scenario.get('error_message', 'Test failed'))
                    failure.set('type', scenario.get('error_type', 'AssertionError'))
                    if 'error_traceback' in scenario:
                        failure.text = scenario['error_traceback']
                
                elif status == 'error':
                    error = ET.SubElement(testcase, 'error')
                    error.set('message', scenario.get('error_message', 'Test error'))
                    error.set('type', scenario.get('error_type', 'Exception'))
                    if 'error_traceback' in scenario:
                        error.text = scenario['error_traceback']
                
                elif status == 'skipped':
                    skipped_elem = ET.SubElement(testcase, 'skipped')
                    skipped_elem.set('message', scenario.get('skip_reason', 'Test skipped'))
                
                # Add system-out for logs
                if 'logs' in scenario:
                    system_out = ET.SubElement(testcase, 'system-out')
                    system_out.text = scenario['logs']
        
        # Pretty print XML
        xml_str = minidom.parseString(ET.tostring(testsuites)).toprettyxml(indent='  ')
        
        # Write to file
        with open(self.output_file, 'w', encoding='utf-8') as f:
            f.write(xml_str)
        
        return str(self.output_file)
    
    def _group_by_test_case(self, test_results: List[Dict]) -> Dict[str, List[Dict]]:
        """Group test results by test case."""
        grouped = {}
        
        for result in test_results:
            test_case_name = result.get('test_case_name', 'Unknown')
            if test_case_name not in grouped:
                grouped[test_case_name] = []
            grouped[test_case_name].append(result)
        
        return grouped


class CSVReportGenerator:
    """Generates CSV reports for data analysis and CI/CD."""
    
    def __init__(self, output_file: str = "reports/test_results.csv"):
        """
        Initialize CSV generator.
        
        Args:
            output_file: Path to output CSV file
        """
        self.output_file = Path(output_file)
        self.output_file.parent.mkdir(parents=True, exist_ok=True)
    
    def generate(
        self,
        test_results: List[Dict[str, Any]]
    ) -> str:
        """
        Generate CSV report.
        
        Args:
            test_results: List of test result dictionaries
        
        Returns:
            Path to generated CSV file
        """
        if not test_results:
            return str(self.output_file)
        
        # Define CSV columns
        fieldnames = [
            'Test Case ID',
            'Scenario ID',
            'Test Case Name',
            'Scenario Name',
            'Test Type',
            'Priority',
            'Execution Group',
            'Status',
            'Duration (s)',
            'Error Message',
            'Error Type',
            'Tags',
            'Endpoint',
            'Timestamp',
            'Author'
        ]
        
        with open(self.output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            
            for result in test_results:
                writer.writerow({
                    'Test Case ID': result.get('test_case_id', ''),
                    'Scenario ID': result.get('scenario_id', ''),
                    'Test Case Name': result.get('test_case_name', ''),
                    'Scenario Name': result.get('scenario_name', ''),
                    'Test Type': result.get('test_type', ''),
                    'Priority': result.get('priority', ''),
                    'Execution Group': result.get('execution_group', ''),
                    'Status': result.get('status', ''),
                    'Duration (s)': f"{result.get('duration', 0.0):.3f}",
                    'Error Message': result.get('error_message', ''),
                    'Error Type': result.get('error_type', ''),
                    'Tags': ','.join(result.get('tags', [])),
                    'Endpoint': result.get('endpoint', ''),
                    'Timestamp': result.get('timestamp', datetime.now().isoformat()),
                    'Author': result.get('author', '')
                })
        
        return str(self.output_file)
    
    def generate_summary_csv(
        self,
        summary: Dict[str, Any],
        output_file: str = None
    ) -> str:
        """
        Generate summary CSV.
        
        Args:
            summary: Summary statistics
            output_file: Optional output file path
        
        Returns:
            Path to generated CSV file
        """
        if output_file is None:
            output_file = self.output_file.parent / "test_summary.csv"
        else:
            output_file = Path(output_file)
        
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Metric', 'Value'])
            
            for key, value in summary.items():
                writer.writerow([key.replace('_', ' ').title(), str(value)])
        
        return str(output_file)
