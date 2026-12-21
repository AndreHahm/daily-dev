#!/usr/bin/env bash
# Fetch all review threads, reviews, issue comments, commits, and metadata for a
# GitHub PR. Emits a single merged JSON document on stdout:
#   {
#     "viewer":        "<login>",   # the account gh is signed in as
#     "meta":          { title, url, headRefName, baseRefName },
#     "reviewThreads": [ ... ],   # each with lastIsOwnReply and lastOwnReplyUrl
#     "reviews":       [ ... ],   # includes submittedAt
#     "issueComments": [ ... ],   # PR conversation comments; author, body, createdAt, url
#     "commits":       [ ... ]    # oid, abbreviatedOid, message, committedDate
#   }
#
# Paginates reviewThreads, reviews, issue comments, and commits to avoid silent
# drops on long PRs. For any thread whose inner comments exceed the initial page,
# walks the remaining comments via node(id:) and merges them back into the thread.
#
# An own reply is a thread comment by the viewer whose body carries the hidden
# <!-- dd-reply --> marker that Daily-Dev's thread replies end with, and that
# is not PENDING: a reply still in the viewer's unsubmitted review is invisible
# to reviewers, so it does not count as handled. Each thread
# gets lastIsOwnReply (its last comment is an own reply) and lastOwnReplyUrl (the
# URL of its latest own reply, or null), so a later run can tell the threads it
# already answered from those with newer reviewer comments.
#
# Usage: fetch-pr-data.sh <owner> <repo> <pr_number> [<host>]
#
# <owner>/<repo> is the PR's base repository, taken from the PR URL. <host> is
# the PR URL's host, such as github.com or a GitHub Enterprise host. Without it,
# gh api asks GH_HOST or else github.com, whatever host the checkout's remote
# names, so pass it whenever the PR is not on github.com.
#
# An identical copy ships with the dd-fetch-pr-comments and dd-resolve-pr-comments skills
# (each skill installs on its own). Change both copies together.

set -euo pipefail

if [ "$#" -lt 3 ] || [ "$#" -gt 4 ]; then
  echo "Usage: $0 <owner> <repo> <pr_number> [<host>]" >&2
  exit 2
fi

owner="$1"
repo="$2"
pr="$3"

# Every gh call below inherits GH_HOST, so one export covers them all.
if [ "$#" -eq 4 ]; then
  case "$4" in
    '' | -* | */* | *[[:space:]]*)
      echo "Invalid host: $4" >&2
      exit 2
      ;;
  esac
  export GH_HOST="$4"
fi

meta_query=$(cat <<'GRAPHQL'
query($owner: String!, $repo: String!, $pr: Int!) {
  viewer { login }
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) { title url headRefName baseRefName }
  }
}
GRAPHQL
)

threads_query=$(cat <<'GRAPHQL'
query($owner: String!, $repo: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      reviewThreads(first: 100, after: $endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved isOutdated
          comments(first: 100) {
            pageInfo { hasNextPage endCursor }
            nodes { author { login } body state path line originalLine diffHunk createdAt url }
          }
        }
      }
    }
  }
}
GRAPHQL
)

reviews_query=$(cat <<'GRAPHQL'
query($owner: String!, $repo: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      reviews(first: 100, after: $endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body state submittedAt }
      }
    }
  }
}
GRAPHQL
)

issue_comments_query=$(cat <<'GRAPHQL'
query($owner: String!, $repo: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      comments(first: 100, after: $endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body createdAt url }
      }
    }
  }
}
GRAPHQL
)

commits_query=$(cat <<'GRAPHQL'
query($owner: String!, $repo: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      commits(first: 100, after: $endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes { commit { oid abbreviatedOid message committedDate } }
      }
    }
  }
}
GRAPHQL
)

thread_tail_query=$(cat <<'GRAPHQL'
query($thread_id: ID!, $cursor: String!) {
  node(id: $thread_id) {
    ... on PullRequestReviewThread {
      comments(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body state path line originalLine diffHunk createdAt url }
      }
    }
  }
}
GRAPHQL
)

meta_data=$(gh api graphql \
  -f query="$meta_query" \
  -f owner="$owner" -f repo="$repo" -F pr="$pr" \
  --jq '.data')
viewer=$(jq -r '.viewer.login' <<<"$meta_data")
meta=$(jq '.repository.pullRequest' <<<"$meta_data")

threads=$(gh api graphql --paginate \
  -f query="$threads_query" \
  -f owner="$owner" -f repo="$repo" -F pr="$pr" \
  --jq '.data.repository.pullRequest.reviewThreads.nodes[]' \
  | jq -s '.')

# Bash turns off errexit inside command substitution, so a failed page fetch in
# this loop would drop the thread and still exit 0. Turn it back on inside;
# with pipefail, the failure then fails the assignment and the script.
threads=$(
  set -e
  jq -c '.[]' <<<"$threads" | while IFS= read -r thread; do
    has_next=$(jq -r '.comments.pageInfo.hasNextPage' <<<"$thread")
    if [ "$has_next" != "true" ]; then
      printf '%s\n' "$thread"
      continue
    fi
    thread_id=$(jq -r '.id' <<<"$thread")
    cursor=$(jq -r '.comments.pageInfo.endCursor' <<<"$thread")
    nodes=$(jq '.comments.nodes' <<<"$thread")
    while [ "$has_next" = "true" ]; do
      page=$(gh api graphql \
        -f query="$thread_tail_query" \
        -f thread_id="$thread_id" -f cursor="$cursor" \
        --jq '.data.node.comments')
      page_nodes=$(jq '.nodes' <<<"$page")
      nodes=$(jq -n --argjson a "$nodes" --argjson b "$page_nodes" '$a + $b')
      has_next=$(jq -r '.pageInfo.hasNextPage' <<<"$page")
      cursor=$(jq -r '.pageInfo.endCursor // ""' <<<"$page")
    done
    jq --argjson nodes "$nodes" '
    .comments.nodes = $nodes
    | .comments.pageInfo.hasNextPage = false
    | .comments.pageInfo.endCursor = null
  ' <<<"$thread"
  done | jq -s '.'
)

reviews=$(gh api graphql --paginate \
  -f query="$reviews_query" \
  -f owner="$owner" -f repo="$repo" -F pr="$pr" \
  --jq '.data.repository.pullRequest.reviews.nodes[]' \
  | jq -s '.')

issue_comments=$(gh api graphql --paginate \
  -f query="$issue_comments_query" \
  -f owner="$owner" -f repo="$repo" -F pr="$pr" \
  --jq '.data.repository.pullRequest.comments.nodes[]' \
  | jq -s '.')

commits=$(gh api graphql --paginate \
  -f query="$commits_query" \
  -f owner="$owner" -f repo="$repo" -F pr="$pr" \
  --jq '.data.repository.pullRequest.commits.nodes[]' \
  | jq -s '.')

jq -n \
  --arg viewer "$viewer" \
  --argjson meta "$meta" \
  --argjson threads "$threads" \
  --argjson reviews "$reviews" \
  --argjson issueComments "$issue_comments" \
  --argjson commits "$commits" \
  '
  def own_reply: (.author.login // "") == $viewer and ((.body // "") | contains("<!-- dd-reply -->")) and .state != "PENDING";
  {
    viewer: $viewer,
    meta: $meta,
    reviewThreads: [$threads[] | . + {
      lastIsOwnReply: ((.comments.nodes | last) // {} | own_reply),
      lastOwnReplyUrl: ([.comments.nodes[] | select(own_reply)] | last | .url?)
    }],
    reviews: $reviews,
    issueComments: $issueComments,
    commits: $commits
  }'
