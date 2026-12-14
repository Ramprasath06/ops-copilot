# ops-copilot

Serverless AI ops assistant. Paste an error log, get a diagnosis (Claude API, or free rule-based fallback).
A CloudWatch alarm on Lambda errors triggers a self-healing Lambda via SNS.

```
Browser -> Lambda Function URL (chat) -> Claude API / rules
chat errors >= 3/min -> CloudWatch Alarm -> SNS -> healer Lambda -> refreshes chat Lambda
```

## One-time setup
1. Create an S3 bucket for Terraform state (versioning on).
2. In AWS IAM, add the GitHub OIDC provider (token.actions.githubusercontent.com) and a role
   trusted by your repo (`repo:<you>/ops-copilot:*`) with permissions for Lambda, IAM, SNS, CloudWatch, S3 state bucket.
3. GitHub repo -> Settings -> Secrets: `AWS_ROLE_ARN`, `TF_STATE_BUCKET`, `APP_TOKEN` (any password),
   `ANTHROPIC_API_KEY` (optional).
4. Push to `main`. The Deploy workflow prints `app_url`.

## Try it
- Open `app_url`, enter your APP_TOKEN, paste: `AccessDenied: s3:GetObject` and click Diagnose.
- Test self-healing: temporarily send bad requests (e.g. invalid JSON POST x3 in a minute) to raise Errors,
  then check the healer's CloudWatch logs.

## Cost
Lambda, SNS, CloudWatch alarm (first 10 free) fit the free tier. The Claude API is paid and optional.
Destroy anytime: `terraform -chdir=infra destroy`.

## Ideas to extend
- Add an n8n workflow that posts alarms to Slack/Teams.
- Add an EKS/ECS or EC2 + AWS Backup module for the DR part of the JD.
- Add Datadog/Grafana dashboards and a `terraform plan` comment on PRs.
