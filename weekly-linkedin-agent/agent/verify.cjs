const { DatabaseSync } = require('node:sqlite');
const db = new DatabaseSync('/home/node/.n8n/database.sqlite', { readOnly: true });
const types = db.prepare('SELECT type, count(*) AS count FROM credentials_entity GROUP BY type').all();
const schedules = db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE '%schedul%' OR name LIKE '%timer%')").all();
console.log(JSON.stringify({credentialTypes:types, schedulerTables:schedules}));
for (const item of schedules) {
  if (!/^[A-Za-z0-9_]+$/.test(item.name)) continue;
  const cols = db.prepare('PRAGMA table_info('+item.name+')').all().map(row => row.name);
  const id = cols.find(key => ['workflowId','workflow_id','ownerId'].includes(key));
  if (!id) continue;
  const safe = cols.filter(key => ['workflowId','workflow_id','ownerId','timezone','enabled','cronExpression','nextRunAt','nextFireAt','next_run_at','next_fire_at','status','state'].includes(key));
  console.log(item.name, db.prepare('SELECT '+safe.join(',')+' FROM '+item.name+' WHERE '+id+'=?').all('RjWeekContent01'));
}
