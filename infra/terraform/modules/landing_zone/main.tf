# The landing zone: immutable batch objects from producers, plus the key
# indexes the warehouse publishes back to them. Producers get write access to
# landing/ and read access to indexes/ - nothing else.

resource "aws_s3_bucket" "this" {
  bucket        = var.bucket_name
  force_destroy = var.force_destroy
  tags          = var.tags
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket                  = aws_s3_bucket.this.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "this" {
  bucket = aws_s3_bucket.this.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  bucket = aws_s3_bucket.this.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "this" {
  bucket = aws_s3_bucket.this.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "this" {
  bucket = aws_s3_bucket.this.id

  rule {
    id     = "landing-tiering"
    status = "Enabled"
    filter {
      prefix = "landing/"
    }
    transition {
      days          = var.landing_ia_after_days
      storage_class = "STANDARD_IA"
    }
    expiration {
      days = var.landing_expire_after_days
    }
    noncurrent_version_expiration {
      noncurrent_days = 7
    }
  }

  rule {
    id     = "index-versions"
    status = "Enabled"
    filter {
      prefix = "indexes/"
    }
    noncurrent_version_expiration {
      noncurrent_days = 2
    }
  }
}

data "aws_iam_policy_document" "tls_only" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.this.arn, "${aws_s3_bucket.this.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "this" {
  bucket = aws_s3_bucket.this.id
  policy = data.aws_iam_policy_document.tls_only.json
}

# Attach this to any producer role (for example trawl's worker).
data "aws_iam_policy_document" "producer" {
  statement {
    sid       = "WriteLanding"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.this.arn}/landing/*"]
  }
  statement {
    sid       = "ReadIndexes"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.this.arn}/indexes/*"]
  }
  statement {
    sid       = "ListIndexes"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.this.arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["indexes/*"]
    }
  }
}

resource "aws_iam_policy" "producer" {
  name   = "${var.bucket_name}-producer"
  policy = data.aws_iam_policy_document.producer.json
  tags   = var.tags
}
