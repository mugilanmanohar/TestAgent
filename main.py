"""Main entry point for the test automation agent system."""

import argparse
import logging
import sys
from pathlib import Path
from dotenv import load_dotenv
from agents.root_agent import RootAgent
from rich.logging import RichHandler


def setup_logging(verbose: bool = False):
    """Setup logging configuration."""
    level = logging.DEBUG if verbose else logging.INFO
    
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(rich_tracebacks=True)]
    )


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Test Automation Agent System - Automated API testing from OpenAPI specifications"
    )
    
    parser.add_argument(
        '--spec',
        type=str,
        required=True,
        help='Path to OpenAPI specification file (YAML or JSON)'
    )
    
    parser.add_argument(
        '--swagger-url',
        type=str,
        help='URL to fetch Swagger specification from API'
    )
    
    parser.add_argument(
        '--base-url',
        type=str,
        help='Base URL of the API for validation and testing'
    )
    
    parser.add_argument(
        '--config',
        type=str,
        default='./config.yaml',
        help='Path to configuration file (default: ./config.yaml)'
    )
    
    parser.add_argument(
        '--stage',
        type=str,
        choices=[
            'parse', 'dependencies', 'validation', 'test_cases',
            'review_cases', 'generate_scripts', 'review_scripts', 'execute'
        ],
        help='Run only up to specified stage (default: run all stages)'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    
    parser.add_argument(
        '--model',
        type=str,
        default='gpt-4-turbo-preview',
        help='OpenAI model to use (default: gpt-4-turbo-preview)'
    )
    
    args = parser.parse_args()
    
    # Load environment variables
    load_dotenv()
    
    # Setup logging
    setup_logging(args.verbose)
    
    # Validate spec file exists
    spec_path = Path(args.spec)
    if not spec_path.exists():
        print(f"Error: Specification file not found: {args.spec}")
        sys.exit(1)
    
    try:
        # Initialize root agent
        root_agent = RootAgent(
            config_path=args.config,
            model=args.model
        )

        # Resolve base_url / swagger_url:
        #   CLI arg wins → then YAML config (api.base_url / api.swagger_url) → then None
        api_cfg = root_agent.config.get('api', {})
        base_url = args.base_url or api_cfg.get('base_url')
        swagger_url = args.swagger_url or api_cfg.get('swagger_url')

        # Execute workflow
        report_data = root_agent.execute(
            spec_path=str(spec_path),
            swagger_url=swagger_url,
            base_url=base_url,
            stage=args.stage
        )
        
        if report_data:
            # Check if tests passed
            if report_data.execution_result.failed > 0 or report_data.execution_result.errors > 0:
                sys.exit(1)
        
        sys.exit(0)
        
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user")
        sys.exit(130)
    except Exception as e:
        logging.error(f"Fatal error: {str(e)}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
