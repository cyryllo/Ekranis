# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from rest_framework import serializers


class EnrollSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128)
    serial = serializers.CharField(max_length=64)
    mac = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    hostname = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    ip = serializers.IPAddressField(required=False, allow_null=True, default=None)
    model = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    os_version = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    agent_version = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")


class CommandResultSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    result = serializers.JSONField(required=False, default=dict)
