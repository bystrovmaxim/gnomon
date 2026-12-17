const action = process.argv[2];
if (action === "plugins") {
  const { verifyPlugins } = await import("./plugins.ts");
  await verifyPlugins();
} else if (action === "isolation") {
  const { isolation } = await import("./isolation.ts");
  await isolation(Number(process.argv[3]));
} else if (action === "follow") {
  const { follow } = await import("./follow.ts");
  await follow();
} else throw new Error("Unknown panel check");
export {};
