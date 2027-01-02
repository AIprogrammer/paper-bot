export async function connect() {
  const response = await fetch("./community.json");
  if (!response.ok) throw new Error("Community configuration unavailable");
  const config = await response.json();
  if (!config.url || !config.publishableKey) return null;
  const {createClient} = await import("https://esm.sh/@supabase/supabase-js@2.49.1");
  const client = createClient(config.url, config.publishableKey);
  async function user() {
    const {data, error} = await client.auth.getUser();
    if (error || !data.user) throw new Error("请先登录 GitHub");
    return data.user;
  }
  return {
    async account() {
      const {data, error} = await client.auth.getUser();
      if (error) return null;
      return data.user;
    },
    async logout() {
      const {error} = await client.auth.signOut();
      if (error) throw error;
    },
    async login() {
      const redirectTo = new URL("./", location.href).href;
      const {error} = await client.auth.signInWithOAuth({provider:"github", options:{redirectTo}});
      if (error) throw error;
    },
    async counts() {
      const {data,error} = await client.rpc("paper_vote_counts");
      if (error) throw error;
      return Object.fromEntries(data.map(row => [row.paper_id, Number(row.votes)]));
    },
    async catalog() {
      const ids = [];
      for (let offset=0;;offset+=1000) {
        const {data,error} = await client.from('papers').select('id').order('id').range(offset,offset+999);
        if (error) throw error;
        ids.push(...data.map(row => row.id));
        if (data.length<1000) return new Set(ids);
      }
    },
    async vote(id) {
      const account = await user();
      const {data,error} = await client.from("votes").select("paper_id").eq("paper_id",id).eq("user_id",account.id);
      if (error) throw error;
      const result = data.length
        ? await client.from("votes").delete().eq("paper_id",id).eq("user_id",account.id)
        : await client.from("votes").upsert({paper_id:id,user_id:account.id}, {onConflict:"paper_id,user_id",ignoreDuplicates:true});
      if (result.error) throw result.error;
    },
    async submit(id,reason) {
      const account = await user();
      const {error} = await client.from("submissions").insert({paper_id:id,user_id:account.id,reason});
      if (error?.code === "23505") throw new Error("你已经推荐过这篇论文");
      if (error) throw error;
    }
  };
}
