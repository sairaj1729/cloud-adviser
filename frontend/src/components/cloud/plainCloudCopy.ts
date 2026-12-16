const copyReplacements: Array<[RegExp, string]> = [
  [/^Running RDS database instance with low average CPU utilization below ([\d.]+)%\.$/i, 'This RDS database averages below $1% CPU use.'],
  [/^RDS database generating active recurring monthly spend\.$/i, 'This RDS database has an ongoing monthly cost.'],
  [/^Review database CPU, connections, and workload requirements before resizing\.$/i, 'Check CPU use, database connections, and workload needs before changing the database size.'],
  [/^Right-size (.+?) \((.+?)\)$/i, 'Resize $1 ($2)'],
  [/^Observed CPU use averages only ([\d.]+)%, leaving excess unallocated capacity\.$/i, 'CPU use averaged $1%, so a smaller size may be enough and cost less.'],
  [/^CPU ([\d.]+)% · Memory ([\d.]+)% over the last 30 days$/i, 'CPU: $1% · Memory: $2% (past 30 days)'],
  [/^Downsize .+? to a more cost-effective instance size\.$/i, 'Consider a smaller size to reduce the monthly cost.'],
  [/^Downsize .+? to a more cost-effective instance class\.$/i, 'Consider a smaller size to reduce the monthly cost.'],
  [/^Usage is consistently lower than expected$/i, 'This resource is used less than expected.'],
  [/^Usage differs from the expected pattern$/i, 'This resource is used differently than usual.'],
  [/^A brief restart \(about 5 minutes\) may be needed$/i, 'The resource may restart for about 5 minutes.'],
  [/^You can restore the previous settings with one click$/i, 'You can undo the change with one click.'],
  [/^No downtime expected$/i, 'The change should not interrupt service.'],
  [/^A backup is made before any change$/i, 'A backup is saved before the change.'],
  [/^Finance team review needed$/i, 'Finance team approval is needed.'],
  [/^Downsizing from (.+?) to (.+?) is safe because (.+?), preserving sufficient headroom for (.+?)\.$/i, 'Switching from $1 to $2 should be safe because $3, leaving enough room for $4.'],
  [/^The estimated savings align with the baseline formula and do not exceed the current cost\.$/i, 'The savings estimate is based on recent usage and is no more than the current cost.'],
  [/^Schedule a maintenance window during off-peak hours to minimize impact on (.+?) workloads\.$/i, 'Schedule the change at a quiet time to limit disruption to $1 workloads.'],
  [/^Modify the RDS instance class to (.+?) using the AWS CLI\.$/i, 'Change the RDS instance size to $1 in AWS.'],
  [/^Monitor CloudWatch metrics for (.+?) for ([\d-]+ hours?) post-change to ensure no performance degradation\.$/i, 'For $2 after the change, check AWS monitoring for $1 to make sure performance stays normal.'],
  [/\bCPU utilization\b/gi, 'CPU use'],
  [/\bmemory utilization\b/gi, 'memory use'],
  [/\bmemory usage\b/gi, 'memory use'],
  [/\bvCPU\b/gi, 'virtual CPU'],
  [/\bRAM\b/g, 'memory'],
  [/\butilization\b/gi, 'use'],
  [/\btelemetry\b/gi, 'usage data'],
  [/\blookback window\b/gi, 'activity period'],
  [/\blookback period\b/gi, 'activity period'],
  [/\bbenchmark\b/gi, 'limit'],
  [/\bbaseline formula\b/gi, 'savings calculation'],
  [/\bheadroom\b/gi, 'spare capacity'],
  [/\bPostgres query caches\b/gi, 'database cache'],
  [/\bquery caches\b/gi, 'database cache'],
  [/\bconnection pools\b/gi, 'database connections'],
  [/\bCloudWatch metrics\b/gi, 'AWS monitoring data'],
  [/\bCloudWatch\b/gi, 'AWS monitoring'],
  [/\bdatabase latency\b/gi, 'database response time'],
  [/\binstance class\b/gi, 'instance size'],
  [/\bIOPS\b/g, 'read/write operations per second'],
  [/\bthroughput\b/gi, 'data transfer speed'],
  [/\bCLI\b/g, 'command line'],
  [/\bdecommission\b/gi, 'remove'],
];

export function plainCloudCopy(text: string): string {
  const formatted = copyReplacements.reduce(
    (copy, [pattern, replacement]) => copy.replace(pattern, replacement),
    text,
  );
  return formatted.replace(
    /\b\d+ virtual CPU\b/g,
    cpuLabel => {
      const count = Number.parseInt(cpuLabel, 10);
      return `${count} virtual CPU${count === 1 ? '' : 's'}`;
    },
  );
}
