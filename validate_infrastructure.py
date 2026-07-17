#!/usr/bin/env python
"""
NeuraChat Docker Compose Validator
Validates docker-compose.yml and all service configurations.
"""

import sys
import yaml
from pathlib import Path


def validate_docker_compose():
    """Validate docker-compose.yml structure."""
    compose_file = Path(__file__).parent.parent / "docker-compose.yml"
    
    if not compose_file.exists():
        return [f"✗ docker-compose.yml not found at {compose_file}"]
    
    try:
        with open(compose_file) as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        return [f"✗ docker-compose.yml YAML parse error: {e}"]
    
    errors = []
    
    # Validate top-level structure
    required_sections = ["services", "volumes", "networks"]
    for section in required_sections:
        if section in config:
            print(f"✓ Section '{section}' exists")
        else:
            errors.append(f"✗ Missing section: {section}")
    
    # Validate services
    services = config.get("services", {})
    required_services = ["api", "worker", "postgres", "redis", "chromadb", "nginx", "prometheus", "grafana"]
    
    print(f"\n✓ Services defined: {', '.join(services.keys())}")
    
    for service in required_services:
        if service in services:
            print(f"✓ Service '{service}' configured")
        else:
            errors.append(f"✗ Missing service: {service}")
    
    # Validate API service
    if "api" in services:
        api_config = services["api"]
        if "build" in api_config:
            print(f"✓ API has build config")
        else:
            errors.append("✗ API missing build config")
        
        if "healthcheck" in api_config:
            print(f"✓ API has healthcheck")
        else:
            errors.append("✗ API missing healthcheck")
    
    # Validate volumes
    volumes = config.get("volumes", {})
    required_volumes = ["postgres_data", "redis_data", "chroma_data"]
    
    for vol in required_volumes:
        if vol in volumes:
            print(f"✓ Volume '{vol}' configured")
        else:
            errors.append(f"✗ Missing volume: {vol}")
    
    # Validate networks
    networks = config.get("networks", {})
    if "neurachat_net" in networks:
        print(f"✓ Network 'neurachat_net' configured")
    else:
        errors.append("✗ Missing network: neurachat_net")
    
    return errors


def validate_dockerfile():
    """Validate Dockerfile.api."""
    dockerfile = Path(__file__).parent.parent / "infrastructure" / "docker" / "Dockerfile.api"
    
    if not dockerfile.exists():
        return [f"✗ Dockerfile.api not found"]
    
    errors = []
    
    with open(dockerfile) as f:
        content = f.read()
    
    # Check for required stages
    stages = ["FROM python:3.12-slim AS base", "AS builder", "AS production"]
    for stage in stages:
        if stage in content:
            print(f"✓ Dockerfile has stage: {stage}")
        else:
            errors.append(f"✗ Dockerfile missing: {stage}")
    
    # Check for production security
    if "neurachat:neurachat" in content or "RUN groupadd" in content:
        print(f"✓ Dockerfile has non-root user")
    else:
        errors.append("✗ Dockerfile missing non-root user")
    
    if "HEALTHCHECK" in content:
        print(f"✓ Dockerfile has HEALTHCHECK")
    else:
        errors.append("✗ Dockerfile missing HEALTHCHECK")
    
    return errors


def validate_nginx():
    """Validate Nginx configuration."""
    nginx_conf = Path(__file__).parent.parent / "infrastructure" / "nginx" / "nginx.conf"
    
    if not nginx_conf.exists():
        return [f"✗ nginx.conf not found"]
    
    errors = []
    
    with open(nginx_conf) as f:
        content = f.read()
    
    required_elements = [
        "upstream neurachat_api",
        "rate_limit_zone",
        "limit_req",
        "proxy_pass",
        "X-Frame-Options",
    ]
    
    for element in required_elements:
        if element in content:
            print(f"✓ nginx.conf has: {element}")
        else:
            errors.append(f"✗ nginx.conf missing: {element}")
    
    return errors


def validate_prometheus():
    """Validate Prometheus configuration."""
    prom_conf = Path(__file__).parent.parent / "infrastructure" / "docker" / "prometheus" / "prometheus.yml"
    
    if not prom_conf.exists():
        return [f"✗ prometheus.yml not found"]
    
    try:
        with open(prom_conf) as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        return [f"✗ prometheus.yml YAML error: {e}"]
    
    errors = []
    
    if "global" in config:
        print(f"✓ Prometheus has global config")
    else:
        errors.append("✗ Prometheus missing global config")
    
    if "scrape_configs" in config:
        print(f"✓ Prometheus has scrape_configs")
    else:
        errors.append("✗ Prometheus missing scrape_configs")
    
    return errors


def main():
    """Run all infrastructure validations."""
    print("=" * 70)
    print("NeuraChat Infrastructure Validator")
    print("=" * 70)
    
    all_errors = []
    
    print("\n[1] Validating docker-compose.yml...")
    all_errors.extend(validate_docker_compose())
    
    print("\n[2] Validating Dockerfile.api...")
    all_errors.extend(validate_dockerfile())
    
    print("\n[3] Validating Nginx configuration...")
    all_errors.extend(validate_nginx())
    
    print("\n[4] Validating Prometheus configuration...")
    all_errors.extend(validate_prometheus())
    
    print("\n" + "=" * 70)
    if all_errors:
        print(f"❌ Infrastructure validation FAILED with {len(all_errors)} error(s):")
        for error in all_errors:
            print(f"  {error}")
        sys.exit(1)
    else:
        print("✅ Infrastructure validation PASSED!")
        sys.exit(0)


if __name__ == "__main__":
    main()
