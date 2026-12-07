import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import toast from "react-hot-toast";
import { z } from "zod";

import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field, Input, Select } from "@/components/ui/Field";
import { useCreateConnection, useTestConnectionParams, useUpdateConnection } from "@/hooks/useConnections";
import { DIALECTS, type Connection, type ConnectionTestResult, type Dialect } from "@/services/connections";

import { TestResult } from "./TestResult";

const schema = z.object({
  name: z.string().trim().min(1, "Give the connection a name").max(200),
  dialect: z.enum(["oracle", "postgresql", "mysql"]),
  host: z.string().trim().min(1, "Enter the host").max(255),
  port: z.coerce.number<string | number>().int().min(1).max(65535),
  database: z.string().trim().min(1, "Required").max(255),
  username: z.string().trim().min(1, "Enter the username").max(255),
  password: z.string().max(1024),
});
type FormInput = z.input<typeof schema>;
type Values = z.output<typeof schema>;

export function ConnectionFormDialog({
  open,
  onClose,
  connection,
}: {
  open: boolean;
  onClose: () => void;
  /** Present when editing; the password field may then be left blank to keep the saved one. */
  connection?: Connection;
}) {
  const editing = Boolean(connection);
  const form = useForm<FormInput, unknown, Values>({
    resolver: zodResolver(schema),
    defaultValues: connection
      ? { ...connection, password: "" }
      : { name: "", dialect: "oracle", host: "", port: 1521, database: "", username: "", password: "" },
  });
  const create = useCreateConnection();
  const update = useUpdateConnection();
  const test = useTestConnectionParams();
  const [result, setResult] = useState<ConnectionTestResult | null>(null);

  const dialect = useWatch({ control: form.control, name: "dialect" });
  const meta = DIALECTS.find((d) => d.value === dialect)!;
  const password = useWatch({ control: form.control, name: "password" });

  const onDialectChange = (next: Dialect) => {
    const prevDefault = DIALECTS.find((d) => d.value === form.getValues("dialect"))!.defaultPort;
    form.setValue("dialect", next);
    // Follow the default port unless the user typed their own.
    if (Number(form.getValues("port")) === prevDefault) {
      form.setValue("port", DIALECTS.find((d) => d.value === next)!.defaultPort);
    }
    setResult(null);
  };

  const runTest = form.handleSubmit((v) => {
    setResult(null);
    test.mutate(
      { dialect: v.dialect, host: v.host, port: v.port, database: v.database, username: v.username, password: v.password },
      { onSuccess: setResult },
    );
  });

  const save = form.handleSubmit((v) => {
    if (!editing && !v.password) {
      form.setError("password", { message: "Enter the password" });
      return;
    }
    const body = { ...v, options: connection?.options ?? {} };
    const done = { onSuccess: () => (toast.success(editing ? "Connection updated" : "Connection saved"), onClose()) };
    if (connection) update.mutate({ id: connection.id, body: { ...body, password: v.password || null } }, done);
    else create.mutate({ ...body, password: v.password }, done);
  });

  const saveError = create.error ?? update.error;
  const errors = form.formState.errors;
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={editing ? `Edit ${connection!.name}` : "New connection"}
      footer={
        <>
          <Button variant="secondary" onClick={runTest} loading={test.isPending} disabled={!password}>
            Test connection
          </Button>
          <Button onClick={save} loading={create.isPending || update.isPending}>
            {editing ? "Save changes" : "Save"}
          </Button>
        </>
      }
    >
      <form className="grid grid-cols-6 gap-3" onSubmit={save} noValidate>
        <Field label="Name" error={errors.name?.message} className="col-span-6">
          <Input placeholder="Core banking (read-only)" autoFocus {...form.register("name")} />
        </Field>
        <Field label="Database type" className="col-span-2">
          <Select value={dialect} onChange={(e) => onDialectChange(e.target.value as Dialect)}>
            {DIALECTS.map((d) => (
              <option key={d.value} value={d.value}>
                {d.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Host" error={errors.host?.message} className="col-span-3">
          <Input placeholder="db.internal" {...form.register("host")} />
        </Field>
        <Field label="Port" error={errors.port?.message} className="col-span-1">
          <Input inputMode="numeric" {...form.register("port")} />
        </Field>
        <Field
          label={meta.databaseLabel}
          error={errors.database?.message}
          hint={dialect === "oracle" ? "e.g. ORCLPDB1 or FREEPDB1" : undefined}
          className="col-span-6"
        >
          <Input {...form.register("database")} />
        </Field>
        <Field label="Username" error={errors.username?.message} className="col-span-3">
          <Input autoComplete="off" {...form.register("username")} />
        </Field>
        <Field
          label="Password"
          error={errors.password?.message}
          hint={editing ? "Leave blank to keep the saved password" : "Stored in your system keychain"}
          className="col-span-3"
        >
          <Input type="password" autoComplete="new-password" {...form.register("password")} />
        </Field>
        <p className="col-span-6 text-xs text-slate-500">
          The tool only reads from source databases. A read-only account is recommended.
        </p>
        {result && <TestResult result={result} className="col-span-6" />}
        {test.error && <TestResult error={test.error.message} className="col-span-6" />}
        {saveError && <TestResult error={saveError.message} className="col-span-6" />}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
